from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.security import get_password_hash
from app.models import AuditLog, BoutiqueUserMembership, User, VideoEvent
from app.services import clip_retention_service, video_storage_service


def _valid_mp4(tag: bytes = b"MP4") -> bytes:
    return b"\x00\x00\x00\x18ftypmp42" + tag * 64


def _seed_event(
    db,
    *,
    boutique_id: str,
    magasin_id: str,
    created_at: datetime,
    clip_status: str = "ready",
    storage_key: str | None = None,
) -> VideoEvent:
    ev = VideoEvent(
        boutique_id=boutique_id,
        magasin_id=magasin_id,
        source="pos_correlation",
        event_type="sale_refund",
        severity="high",
        started_at=created_at - timedelta(seconds=15),
        ended_at=created_at + timedelta(seconds=15),
        clip_status=clip_status,
        clip_storage_key=storage_key,
        review_status="pending",
        created_at=created_at,
    )
    db.add(ev)
    db.flush()
    return ev


def test_purge_expired_clips_cutoff_dry_run_and_idempotence(multi_tenant_env, tmp_path, monkeypatch):
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    mag_a1 = multi_tenant_env["magasin_a1"]

    upload_dir = tmp_path / "clips"
    monkeypatch.setattr(video_storage_service.settings, "LOCAL_UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(video_storage_service.settings, "S3_BUCKET", None)

    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    key_old = video_storage_service.store_video_clip(_valid_mp4(), "video/mp4", btq_a.id, "evt-old")
    key_recent = video_storage_service.store_video_clip(_valid_mp4(), "video/mp4", btq_a.id, "evt-recent")

    ev_old = _seed_event(
        db,
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        created_at=now - timedelta(days=35),
        clip_status="ready",
        storage_key=key_old,
    )
    ev_missing_file = _seed_event(
        db,
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        created_at=now - timedelta(days=40),
        clip_status="ready",
        storage_key=f"boutiques/{btq_a.id}/clips/already_gone.mp4",
    )
    ev_recent = _seed_event(
        db,
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        created_at=now - timedelta(days=10),
        clip_status="ready",
        storage_key=key_recent,
    )
    ev_requested = _seed_event(
        db,
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        created_at=now - timedelta(days=45),
        clip_status="requested",
        storage_key=None,
    )
    db.commit()

    dry = clip_retention_service.purge_expired_clips(
        db, btq_a.id, retention_days=30, now=now, dry_run=True
    )
    assert dry["scanned"] == 2
    assert dry["expired_count"] == 2
    assert dry["files_deleted"] == 0
    assert (Path(upload_dir) / key_old).is_file()

    res = clip_retention_service.purge_expired_clips(
        db, btq_a.id, retention_days=30, now=now, dry_run=False
    )
    assert res["scanned"] == 2
    assert res["expired_count"] == 2
    assert res["files_deleted"] == 1
    assert res["storage_errors"] == 0

    db.refresh(ev_old)
    db.refresh(ev_missing_file)
    db.refresh(ev_recent)
    db.refresh(ev_requested)

    assert ev_old.clip_status == "expired"
    assert ev_old.clip_storage_key is None
    assert not (Path(upload_dir) / key_old).exists()

    assert ev_missing_file.clip_status == "expired"
    assert ev_missing_file.clip_storage_key is None

    assert ev_recent.clip_status == "ready"
    assert ev_recent.clip_storage_key == key_recent
    assert (Path(upload_dir) / key_recent).is_file()

    assert ev_requested.clip_status == "requested"


def test_purge_expired_clips_keeps_ready_on_storage_error(multi_tenant_env, monkeypatch):
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    mag_a1 = multi_tenant_env["magasin_a1"]

    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    ev = _seed_event(
        db,
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        created_at=now - timedelta(days=60),
        clip_status="ready",
        storage_key=f"boutiques/{btq_a.id}/clips/fail.mp4",
    )
    db.commit()

    def boom(_: str) -> bool:
        raise RuntimeError("S3 unavailable")

    monkeypatch.setattr(clip_retention_service, "delete_video_clip", boom)
    res = clip_retention_service.purge_expired_clips(db, btq_a.id, retention_days=30, now=now)
    assert res["scanned"] == 1
    assert res["expired_count"] == 0
    assert res["storage_errors"] == 1

    db.refresh(ev)
    assert ev.clip_status == "ready"
    assert ev.clip_storage_key is not None


def test_purge_endpoint_rbac_audit_and_all_boutiques_isolation(
    multi_tenant_env, tmp_path, monkeypatch
):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    btq_b = multi_tenant_env["boutique_b"]
    mag_a1 = multi_tenant_env["magasin_a1"]
    merchant = multi_tenant_env["merchant"]
    cashier = multi_tenant_env["cashier"]
    make_headers = multi_tenant_env["make_headers"]

    monkeypatch.setattr(video_storage_service.settings, "LOCAL_UPLOAD_DIR", str(tmp_path / "clips"))
    monkeypatch.setattr(video_storage_service.settings, "S3_BUCKET", None)

    manager = User(
        username="manager_fx",
        email="manager_fx@test.local",
        hashed_password=get_password_hash("Secret123!"),
        role="manager",
        permissions=["surveillance.view"],
        is_active=True,
    )
    db.add(manager)
    db.flush()
    db.add(
        BoutiqueUserMembership(
            boutique_id=btq_a.id,
            user_id=manager.id,
            role="manager",
            assigned_magasin_ids=[mag_a1.id],
        )
    )

    old_ts = datetime.now(timezone.utc) - timedelta(days=45)
    key_a = video_storage_service.store_video_clip(_valid_mp4(), "video/mp4", btq_a.id, "evt-a")
    key_b = video_storage_service.store_video_clip(_valid_mp4(), "video/mp4", btq_b.id, "evt-b")

    ev_a = _seed_event(
        db,
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        created_at=old_ts,
        clip_status="ready",
        storage_key=key_a,
    )
    ev_b = _seed_event(
        db,
        boutique_id=btq_b.id,
        magasin_id=mag_a1.id,
        created_at=old_ts,
        clip_status="ready",
        storage_key=key_b,
    )
    db.commit()

    res_cashier = client.post(
        "/api/v1/surveillance/events/purge-expired",
        headers=make_headers(cashier, btq_a, mag_a1),
        json={"retention_days": 30},
    )
    assert res_cashier.status_code == 403

    res_manager = client.post(
        "/api/v1/surveillance/events/purge-expired",
        headers=make_headers(manager, btq_a, mag_a1),
        json={"retention_days": 30},
    )
    assert res_manager.status_code == 403

    res_owner = client.post(
        "/api/v1/surveillance/events/purge-expired",
        headers=make_headers(merchant, btq_a),
        json={"retention_days": 30, "dry_run": False},
    )
    assert res_owner.status_code == 200
    body = res_owner.json()
    assert body["boutique_id"] == btq_a.id
    assert body["expired_count"] == 1
    assert body["files_deleted"] == 1

    db.refresh(ev_a)
    db.refresh(ev_b)
    assert ev_a.clip_status == "expired"
    assert ev_b.clip_status == "ready"
    assert (Path(video_storage_service.settings.LOCAL_UPLOAD_DIR) / key_b).is_file()

    audit_row = (
        db.query(AuditLog)
        .filter(AuditLog.boutique_id == btq_a.id, AuditLog.action == "VIDEO_CLIP_RETENTION_PURGE")
        .first()
    )
    assert audit_row is not None
    assert audit_row.details["expired_count"] == 1

    all_res = clip_retention_service.purge_expired_clips_all_boutiques(db, retention_days=30)
    assert all_res["boutiques_processed"] == 2
    assert all_res["expired_count"] == 1
    assert all_res["files_deleted"] == 1
    db.refresh(ev_b)
    assert ev_b.clip_status == "expired"
    assert not (Path(video_storage_service.settings.LOCAL_UPLOAD_DIR) / key_b).exists()
