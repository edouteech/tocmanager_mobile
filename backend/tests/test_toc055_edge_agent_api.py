from datetime import datetime, timedelta, timezone

from app.models import Camera, ClipRequest, VideoEvent


def _seed_nodes_and_cameras(env):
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
        json={"magasin_id": mag_a1.id, "name": "Box Akpakpa"},
    ).json()
    n2 = client.post(
        "/api/v1/surveillance/edge-nodes",
        headers=hdr_a,
        json={"magasin_id": mag_a2.id, "name": "Box Ganhi"},
    ).json()

    cam_a1 = Camera(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        edge_node_id=n1["id"],
        name="Caisse 1",
        location="caisse",
        stream_key="akp_caisse_1",
        is_active=True,
        status="offline",
    )
    cam_a2 = Camera(
        boutique_id=btq_a.id,
        magasin_id=mag_a2.id,
        edge_node_id=n2["id"],
        name="Caisse 2",
        location="caisse",
        stream_key="gan_caisse_1",
        is_active=True,
        status="offline",
    )
    db.add_all([cam_a1, cam_a2])
    db.commit()
    return n1, n2, cam_a1, cam_a2


def test_edge_heartbeat_and_camera_scoping(multi_tenant_env):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    n1, n2, cam_a1, cam_a2 = _seed_nodes_and_cameras(multi_tenant_env)
    hdr_n1 = {"X-Edge-Token": n1["plain_api_token"]}

    assert client.post("/api/v1/surveillance/edge/heartbeat", json={}).status_code == 401

    res_hb = client.post(
        "/api/v1/surveillance/edge/heartbeat",
        headers=hdr_n1,
        json={
            "firmware_version": "toc-edge-1.2.0",
            "camera_statuses": {"akp_caisse_1": "online", "gan_caisse_1": "online"},
        },
    )
    assert res_hb.status_code == 200
    body = res_hb.json()
    assert body["status"] == "online"
    assert body["updated_cameras"] == 1

    db.refresh(cam_a1)
    db.refresh(cam_a2)
    assert cam_a1.status == "online"
    assert cam_a2.status == "offline"

    res_cams = client.get("/api/v1/surveillance/edge/cameras", headers=hdr_n1)
    assert res_cams.status_code == 200
    assert [c["stream_key"] for c in res_cams.json()] == ["akp_caisse_1"]


def test_edge_event_ingest_dedup_and_clip_fail_isolation(multi_tenant_env):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    n1, n2, _, _ = _seed_nodes_and_cameras(multi_tenant_env)
    hdr_n1 = {"X-Edge-Token": n1["plain_api_token"]}
    hdr_n2 = {"X-Edge-Token": n2["plain_api_token"]}

    now = datetime.now(timezone.utc)
    bad_payload = {
        "stream_key": "gan_caisse_1",
        "started_at": now.isoformat(),
        "ended_at": (now + timedelta(seconds=5)).isoformat(),
    }
    assert client.post("/api/v1/surveillance/edge/events", headers=hdr_n1, json=bad_payload).status_code == 404

    payload = {
        "stream_key": "akp_caisse_1",
        "event_type": "drawer_open",
        "severity": "high",
        "started_at": (now - timedelta(seconds=5)).isoformat(),
        "ended_at": now.isoformat(),
        "external_event_id": "frigate-evt-42",
        "request_clip": True,
        "metadata_json": {"frigate_score": 0.91},
    }
    res1 = client.post("/api/v1/surveillance/edge/events", headers=hdr_n1, json=payload)
    assert res1.status_code == 201
    d1 = res1.json()
    assert d1["deduplicated"] is False
    assert d1["clip_request_id"] is not None
    assert d1["event"]["clip_status"] == "requested"

    res2 = client.post("/api/v1/surveillance/edge/events", headers=hdr_n1, json=payload)
    assert res2.status_code == 201
    d2 = res2.json()
    assert d2["deduplicated"] is True
    assert d2["event"]["id"] == d1["event"]["id"]
    assert db.query(VideoEvent).count() == 1
    assert db.query(ClipRequest).count() == 1

    req_id = d1["clip_request_id"]
    res_forbidden = client.post(
        f"/api/v1/surveillance/edge/clip-requests/{req_id}/fail",
        headers=hdr_n2,
        json={"error_message": "Cross magasin attempt"},
    )
    assert res_forbidden.status_code == 403

    res_fail = client.post(
        f"/api/v1/surveillance/edge/clip-requests/{req_id}/fail",
        headers=hdr_n1,
        json={"error_message": "RTSP stream offline"},
    )
    assert res_fail.status_code == 200
    assert res_fail.json()["status"] == "failed"
    assert res_fail.json()["video_event_clip_status"] == "failed"
    req_row = db.query(ClipRequest).filter(ClipRequest.id == req_id).first()
    assert req_row.status == "failed"
    assert req_row.error_message == "RTSP stream offline"

    ev_row = db.query(VideoEvent).filter(VideoEvent.id == d1["event"]["id"]).first()
    assert ev_row.clip_status == "failed"
    assert ev_row.metadata_json.get("clip_error") == "RTSP stream offline"

    # A stale failure must not downgrade an event whose clip is already ready
    ev_ready = VideoEvent(
        boutique_id=ev_row.boutique_id,
        magasin_id=ev_row.magasin_id,
        camera_id=ev_row.camera_id,
        source="edge",
        event_type="drawer_open",
        severity="high",
        started_at=now - timedelta(seconds=10),
        ended_at=now,
        clip_status="ready",
        clip_storage_key="boutiques/test/ready.mp4",
        review_status="pending",
    )
    db.add(ev_ready)
    db.flush()
    stale_req = ClipRequest(
        boutique_id=ev_row.boutique_id,
        magasin_id=ev_row.magasin_id,
        camera_id=ev_row.camera_id,
        video_event_id=ev_ready.id,
        window_start=now - timedelta(seconds=10),
        window_end=now,
        status="pending",
    )
    db.add(stale_req)
    db.commit()

    res_stale = client.post(
        f"/api/v1/surveillance/edge/clip-requests/{stale_req.id}/fail",
        headers=hdr_n1,
        json={"error_message": "Late timeout"},
    )
    assert res_stale.status_code == 200
    assert res_stale.json()["video_event_clip_status"] == "ready"
    db.refresh(ev_ready)
    assert ev_ready.clip_status == "ready"
