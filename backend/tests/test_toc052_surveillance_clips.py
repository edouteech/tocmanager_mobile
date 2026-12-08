from datetime import datetime, timedelta, timezone

from app.models import AuditLog, Camera, ClipRequest, VideoEvent
from app.services import video_storage_service


def _valid_mp4_bytes(extra_len: int = 2048) -> bytes:
    return b"\x00\x00\x00\x18ftypmp42" + (b"A" * extra_len)


def _setup_edge_and_event(env):
    client = env["client"]
    db = env["db"]
    btq_a = env["boutique_a"]
    mag_a1 = env["magasin_a1"]
    mag_a2 = env["magasin_a2"]
    merchant = env["merchant"]
    hdr_a = env["make_headers"](merchant, btq_a)

    n1 = client.post(
        "/api/v1/surveillance/edge-nodes",
        headers=hdr_a,
        json={"magasin_id": mag_a1.id, "name": "Node A1"},
    ).json()
    n2 = client.post(
        "/api/v1/surveillance/edge-nodes",
        headers=hdr_a,
        json={"magasin_id": mag_a2.id, "name": "Node A2"},
    ).json()
    cam = Camera(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        edge_node_id=n1["id"],
        name="Caisse A1",
        location="caisse",
        stream_key="cam_a1_01",
        is_active=True,
    )
    db.add(cam)
    db.flush()

    now = datetime.now(timezone.utc)
    ev = VideoEvent(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        camera_id=cam.id,
        source="pos_correlation",
        event_type="sale_refund",
        severity="high",
        started_at=now - timedelta(seconds=15),
        ended_at=now + timedelta(seconds=15),
        clip_status="requested",
        review_status="pending",
    )
    db.add(ev)
    db.flush()
    req = ClipRequest(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        camera_id=cam.id,
        video_event_id=ev.id,
        window_start=ev.started_at,
        window_end=ev.ended_at,
        status="pending",
    )
    db.add(req)
    db.commit()
    return n1, n2, ev, req, hdr_a


def test_edge_upload_range_206_streaming_and_review(multi_tenant_env, tmp_path, monkeypatch):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    btq_b = multi_tenant_env["boutique_b"]
    merchant = multi_tenant_env["merchant"]
    cashier = multi_tenant_env["cashier"]
    mag_a1 = multi_tenant_env["magasin_a1"]

    monkeypatch.setattr(video_storage_service.settings, "LOCAL_UPLOAD_DIR", str(tmp_path / "clips"))
    monkeypatch.setattr(video_storage_service.settings, "S3_BUCKET", None)

    n1, n2, ev, req, hdr_a = _setup_edge_and_event(multi_tenant_env)
    hdr_b = multi_tenant_env["make_headers"](merchant, btq_b)
    hdr_cashier = multi_tenant_env["make_headers"](cashier, btq_a, mag_a1)

    assert client.get("/api/v1/surveillance/edge/clip-requests", headers={"X-Edge-Token": "bad"}).status_code == 401
    res_reqs_a1 = client.get(
        "/api/v1/surveillance/edge/clip-requests",
        headers={"X-Edge-Token": n1["plain_api_token"]},
    )
    assert res_reqs_a1.status_code == 200
    assert [r["id"] for r in res_reqs_a1.json()] == [req.id]

    # Node from Magasin A2 cannot see or upload Magasin A1's clip request
    assert client.get(
        "/api/v1/surveillance/edge/clip-requests",
        headers={"X-Edge-Token": n2["plain_api_token"]},
    ).json() == []
    mp4 = _valid_mp4_bytes(2048)
    res_cross_mag = client.post(
        f"/api/v1/surveillance/edge/clip-requests/{req.id}/upload",
        headers={"X-Edge-Token": n2["plain_api_token"]},
        files={"file": ("clip.mp4", mp4, "video/mp4")},
    )
    assert res_cross_mag.status_code == 403

    # Reject fake txt renamed as mp4 and oversized clip
    res_fake = client.post(
        f"/api/v1/surveillance/edge/clip-requests/{req.id}/upload",
        headers={"X-Edge-Token": n1["plain_api_token"]},
        files={"file": ("evil.mp4", b"<html>not a video</html>", "video/mp4")},
    )
    assert res_fake.status_code == 415

    monkeypatch.setattr(video_storage_service.settings, "SURVEILLANCE_CLIP_MAX_MB", 1)
    res_big = client.post(
        f"/api/v1/surveillance/edge/clip-requests/{req.id}/upload",
        headers={"X-Edge-Token": n1["plain_api_token"]},
        files={"file": ("big.mp4", _valid_mp4_bytes(1024 * 1024 + 64), "video/mp4")},
    )
    assert res_big.status_code == 413
    monkeypatch.setattr(video_storage_service.settings, "SURVEILLANCE_CLIP_MAX_MB", 50)

    # Valid upload by Node A1
    res_ok = client.post(
        f"/api/v1/surveillance/edge/clip-requests/{req.id}/upload",
        headers={"X-Edge-Token": n1["plain_api_token"]},
        files={"file": ("clip.mp4", mp4, "video/mp4")},
    )
    assert res_ok.status_code == 200, res_ok.text
    assert res_ok.json()["clip_status"] == "ready"

    # Playback token + HTTP 206 Partial Content range request
    tok_res = client.post(f"/api/v1/surveillance/events/{ev.id}/clip-token", headers=hdr_a)
    assert tok_res.status_code == 200
    clip_tok = tok_res.json()["token"]

    range_res = client.get(
        f"/api/v1/surveillance/events/{ev.id}/clip?token={clip_tok}",
        headers={"Range": "bytes=0-1023"},
    )
    assert range_res.status_code == 206
    assert range_res.headers["Content-Range"] == f"bytes 0-1023/{len(mp4)}"
    assert len(range_res.content) == 1024
    assert range_res.content == mp4[:1024]

    # Wrong event_id or bad token rejected; cashier direct Bearer rejected
    assert client.get(f"/api/v1/surveillance/events/other-id/clip?token={clip_tok}").status_code == 403
    assert client.get(f"/api/v1/surveillance/events/{ev.id}/clip?token=invalid").status_code == 401
    assert client.get(f"/api/v1/surveillance/events/{ev.id}/clip", headers=hdr_cashier).status_code == 403

    # Review workflow + cross-boutique rejection + AuditLog
    assert client.post(
        f"/api/v1/surveillance/events/{ev.id}/review",
        headers=hdr_b,
        json={"review_status": "confirmed"},
    ).status_code == 404

    rev_res = client.post(
        f"/api/v1/surveillance/events/{ev.id}/review",
        headers=hdr_a,
        json={"review_status": "false_positive", "review_notes": "Client present"},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["review_status"] == "false_positive"
    assert rev_res.json()["review_notes"] == "Client present"

    actions = {a.action for a in db.query(AuditLog).filter(AuditLog.boutique_id == btq_a.id).all()}
    assert {"VIDEO_CLIP_ACCESS", "VIDEO_EVENT_REVIEW"}.issubset(actions)


def test_admin_test_clip_upload_endpoint(multi_tenant_env, tmp_path, monkeypatch):
    client = multi_tenant_env["client"]
    monkeypatch.setattr(video_storage_service.settings, "LOCAL_UPLOAD_DIR", str(tmp_path / "clips"))
    monkeypatch.setattr(video_storage_service.settings, "S3_BUCKET", None)

    _, _, ev, _, hdr_a = _setup_edge_and_event(multi_tenant_env)
    res = client.post(
        f"/api/v1/surveillance/events/{ev.id}/clip/upload",
        headers=hdr_a,
        files={"file": ("demo.mp4", _valid_mp4_bytes(512), "video/mp4")},
    )
    assert res.status_code == 200, res.text
    assert res.json()["clip_status"] == "ready"
