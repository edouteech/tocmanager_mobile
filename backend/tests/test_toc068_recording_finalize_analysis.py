from datetime import datetime, timedelta, timezone

from app.api.v1.endpoints import surveillance_recordings
from app.core.config import settings
from app.models import Camera, VideoEvent
from app.services import video_storage_service

MP4_BYTES = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + (b"\x00" * 64)


def test_finalize_recording_reschedules_only_pending_unanalyzed_events(multi_tenant_env, tmp_path, monkeypatch):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    mag_a1 = multi_tenant_env["magasin_a1"]
    merchant = multi_tenant_env["merchant"]
    hdr_a = multi_tenant_env["make_headers"](merchant, btq_a)

    monkeypatch.setattr(video_storage_service.settings, "LOCAL_UPLOAD_DIR", str(tmp_path / "rec"))
    monkeypatch.setattr(video_storage_service.settings, "S3_BUCKET", None)
    monkeypatch.setattr(settings, "SURVEILLANCE_VLM_ENABLED", True)

    scheduled = []
    monkeypatch.setattr(
        surveillance_recordings,
        "analyze_video_event_pipeline",
        lambda ev_id, btq_id: scheduled.append((ev_id, btq_id)),
    )

    node_a1 = client.post(
        "/api/v1/surveillance/edge-nodes",
        headers=hdr_a,
        json={"magasin_id": mag_a1.id, "name": "Edge 068"},
    ).json()
    plain_tok = node_a1["plain_api_token"]

    cam = Camera(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        edge_node_id=node_a1["id"],
        name="Cam Caisse",
        stream_key="cam_068",
        is_active=True,
    )
    db.add(cam)
    db.commit()

    t0 = datetime.now(timezone.utc) - timedelta(seconds=60)
    headers = {"X-Edge-Token": plain_tok}

    # 1. Initial upload (finalize=False) creates recording
    r1 = client.post(
        "/api/v1/surveillance/edge/recordings/upload",
        headers=headers,
        data={
            "stream_key": "cam_068",
            "started_at": t0.isoformat(),
            "finalize": "false",
        },
        files={"file": ("seg.mp4", MP4_BYTES, "video/mp4")},
    )
    assert r1.status_code == 200
    rec_id = r1.json()["id"]
    assert scheduled == []

    # 2. Seed 2 events linked to recording: 1 pending without ai_summary, 1 already analyzed
    ev_pending = VideoEvent(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        camera_id=cam.id,
        recording_id=rec_id,
        source="edge",
        event_type="intrusion",
        severity="high",
        started_at=t0 + timedelta(seconds=10),
        ended_at=t0 + timedelta(seconds=15),
        alert_timestamp=t0 + timedelta(seconds=10),
        alert_offset_seconds=10.0,
        clip_status="ready",
        review_status="pending",
        ai_summary=None,
    )
    ev_done = VideoEvent(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        camera_id=cam.id,
        recording_id=rec_id,
        source="edge",
        event_type="intrusion",
        severity="high",
        started_at=t0 + timedelta(seconds=20),
        ended_at=t0 + timedelta(seconds=25),
        alert_timestamp=t0 + timedelta(seconds=20),
        alert_offset_seconds=20.0,
        clip_status="ready",
        review_status="pending",
        ai_summary="RAS",
    )
    db.add_all([ev_pending, ev_done])
    db.commit()

    # 3. Upload with finalize=False -> no re-analysis triggered
    r2 = client.post(
        "/api/v1/surveillance/edge/recordings/upload",
        headers=headers,
        data={
            "stream_key": "cam_068",
            "recording_id": rec_id,
            "started_at": t0.isoformat(),
            "finalize": "false",
        },
        files={"file": ("seg.mp4", MP4_BYTES + b"\x00\x01", "video/mp4")},
    )
    assert r2.status_code == 200
    assert scheduled == []

    # 4. Upload with finalize=True -> only ev_pending is scheduled
    r3 = client.post(
        "/api/v1/surveillance/edge/recordings/upload",
        headers=headers,
        data={
            "stream_key": "cam_068",
            "recording_id": rec_id,
            "started_at": t0.isoformat(),
            "ended_at": (t0 + timedelta(seconds=60)).isoformat(),
            "finalize": "true",
        },
        files={"file": ("seg.mp4", MP4_BYTES + b"\x00\x01\x02", "video/mp4")},
    )
    assert r3.status_code == 200
    assert scheduled == [(ev_pending.id, btq_a.id)]
