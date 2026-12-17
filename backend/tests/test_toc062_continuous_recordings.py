from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.models import Camera, ClipRequest, VideoEvent, VideoRecording
from app.services import clip_retention_service, video_recording_service, video_storage_service


def _valid_mp4(tag: bytes = b"REC") -> bytes:
    return b"\x00\x00\x00\x18ftypmp42" + tag * 256


def _seed_node_and_cams(env):
    client = env["client"]
    db = env["db"]
    btq_a = env["boutique_a"]
    btq_b = env["boutique_b"]
    mag_a1 = env["magasin_a1"]
    merchant = env["merchant"]
    hdr_a = env["make_headers"](merchant, btq_a)

    node_a1 = client.post(
        "/api/v1/surveillance/edge-nodes",
        headers=hdr_a,
        json={"magasin_id": mag_a1.id, "name": "Node A1"},
    ).json()
    cam_a = Camera(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        edge_node_id=node_a1["id"],
        name="Caisse Principale",
        location="caisse",
        stream_key="akp_caisse_main",
        is_active=True,
    )
    cam_b = Camera(
        boutique_id=btq_b.id,
        magasin_id=mag_a1.id,
        name="Caisse B",
        location="caisse",
        stream_key="btq_b_cam",
        is_active=True,
    )
    db.add_all([cam_a, cam_b])
    db.commit()
    return node_a1, cam_a, cam_b, hdr_a


def test_progressive_recording_upload_seek_playback_and_tenant_isolation(
    multi_tenant_env, tmp_path, monkeypatch
):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    btq_b = multi_tenant_env["boutique_b"]
    merchant = multi_tenant_env["merchant"]
    hdr_b = multi_tenant_env["make_headers"](merchant, btq_b)

    monkeypatch.setattr(video_storage_service.settings, "LOCAL_UPLOAD_DIR", str(tmp_path / "rec"))
    monkeypatch.setattr(video_storage_service.settings, "S3_BUCKET", None)

    node_a1, cam_a, _, hdr_a = _seed_node_and_cams(multi_tenant_env)
    edge_hdr = {"X-Edge-Token": node_a1["plain_api_token"]}
    t0 = datetime(2026, 12, 17, 10, 0, 0, tzinfo=timezone.utc)

    # 1. Initial in-progress segment upload (finalize=False)
    part1 = _valid_mp4(b"P1")
    up1 = client.post(
        "/api/v1/surveillance/edge/recordings/upload",
        headers=edge_hdr,
        data={
            "stream_key": cam_a.stream_key,
            "started_at": t0.isoformat(),
            "duration_seconds": "60",
            "finalize": "false",
        },
        files={"file": ("seg.mp4", part1, "video/mp4")},
    )
    assert up1.status_code == 200, up1.text
    rec1 = up1.json()
    assert rec1["status"] == "recording"
    rec_id = rec1["id"]

    # Stream while recording -> HTTP 206 + Cache-Control: no-store
    stream_live = client.get(
        f"/api/v1/surveillance/recordings/{rec_id}/stream",
        headers={**hdr_a, "Range": "bytes=0-127"},
    )
    assert stream_live.status_code == 206
    assert stream_live.headers["Cache-Control"] == "no-store"
    assert stream_live.content == part1[:128]

    # Boutique B cannot list or stream Boutique A's recording
    assert client.get("/api/v1/surveillance/recordings", headers=hdr_b).json() == []
    assert (
        client.get(
            f"/api/v1/surveillance/recordings/{rec_id}/stream",
            headers=hdr_b,
        ).status_code
        == 404
    )

    # 2. Progressive overwrite + finalize=True
    part2 = _valid_mp4(b"P2")
    up2 = client.post(
        "/api/v1/surveillance/edge/recordings/upload",
        headers=edge_hdr,
        data={
            "stream_key": cam_a.stream_key,
            "started_at": t0.isoformat(),
            "ended_at": (t0 + timedelta(minutes=5)).isoformat(),
            "recording_id": rec_id,
            "finalize": "true",
        },
        files={"file": ("seg.mp4", part2, "video/mp4")},
    )
    assert up2.status_code == 200, up2.text
    assert up2.json()["status"] == "ready"
    assert up2.json()["duration_seconds"] == 300.0

    # 3. Edge event with timestamp inside recording auto-links without ClipRequest
    alert_ts = t0 + timedelta(seconds=125)
    ev_res = client.post(
        "/api/v1/surveillance/edge/events",
        headers=edge_hdr,
        json={
            "stream_key": cam_a.stream_key,
            "event_type": "drawer_open",
            "severity": "high",
            "started_at": alert_ts.isoformat(),
            "ended_at": (alert_ts + timedelta(seconds=5)).isoformat(),
            "alert_timestamp": alert_ts.isoformat(),
            "request_clip": True,
        },
    )
    assert ev_res.status_code == 201, ev_res.text
    ev_body = ev_res.json()
    assert ev_body["clip_request_id"] is None
    assert ev_body["event"]["recording_id"] == rec_id
    assert ev_body["event"]["alert_offset_seconds"] == 125.0
    assert ev_body["event"]["clip_status"] == "ready"

    # Playback token exposes seek_offset_seconds + recording playback_mode
    tok = client.post(
        f"/api/v1/surveillance/events/{ev_body['event']['id']}/clip-token",
        headers=hdr_a,
    )
    assert tok.status_code == 200, tok.text
    tok_data = tok.json()
    assert tok_data["playback_mode"] == "recording"
    assert tok_data["recording_id"] == rec_id
    assert tok_data["seek_offset_seconds"] == 125.0

    ev_stream = client.get(
        f"{tok_data['playback_url']}",
        headers={"Range": "bytes=0-63"},
    )
    assert ev_stream.status_code == 206
    assert ev_stream.content == part2[:64]


def test_boundary_segments_backfill_timezone_and_retention_cascade(
    multi_tenant_env, tmp_path, monkeypatch
):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]

    monkeypatch.setattr(video_storage_service.settings, "LOCAL_UPLOAD_DIR", str(tmp_path / "rec"))
    monkeypatch.setattr(video_storage_service.settings, "S3_BUCKET", None)

    node_a1, cam_a, _, _ = _seed_node_and_cams(multi_tenant_env)
    edge_hdr = {"X-Edge-Token": node_a1["plain_api_token"]}

    # Naive vs aware UTC offset calculation
    naive_start = datetime(2026, 12, 17, 9, 0, 0)
    aware_alert = datetime(2026, 12, 17, 10, 1, 15, tzinfo=timezone(timedelta(hours=1)))
    assert video_recording_service.compute_alert_offset_seconds(naive_start, aware_alert) == 75.0

    # Event arrives BEFORE recording segment is uploaded -> creates ClipRequest initially
    t_seg1 = datetime(2026, 12, 17, 11, 0, 0, tzinfo=timezone.utc)
    t_seg2 = t_seg1 + timedelta(minutes=5)
    early_alert = t_seg1 + timedelta(seconds=42)
    ev_early = client.post(
        "/api/v1/surveillance/edge/events",
        headers=edge_hdr,
        json={
            "stream_key": cam_a.stream_key,
            "event_type": "intrusion",
            "severity": "high",
            "started_at": early_alert.isoformat(),
            "ended_at": (early_alert + timedelta(seconds=4)).isoformat(),
            "request_clip": True,
        },
    ).json()
    assert ev_early["clip_request_id"] is not None

    # Upload seg1 -> backfills early event & completes pending ClipRequest
    seg1 = client.post(
        "/api/v1/surveillance/edge/recordings/upload",
        headers=edge_hdr,
        data={
            "stream_key": cam_a.stream_key,
            "started_at": t_seg1.isoformat(),
            "ended_at": t_seg2.isoformat(),
            "finalize": "true",
        },
        files={"file": ("seg1.mp4", _valid_mp4(b"S1"), "video/mp4")},
    ).json()
    assert seg1["linked_events"] == 1
    ev_row = db.query(VideoEvent).filter(VideoEvent.id == ev_early["event"]["id"]).first()
    assert ev_row.recording_id == seg1["id"]
    assert ev_row.alert_offset_seconds == 42.0
    assert ev_row.clip_status == "ready"
    req_row = db.query(ClipRequest).filter(ClipRequest.video_event_id == ev_row.id).first()
    assert req_row.status == "completed"

    # Upload consecutive seg2 touching boundary t_seg2 -> alert at exact boundary t_seg2 selects seg2 (offset 0.0)
    seg2 = client.post(
        "/api/v1/surveillance/edge/recordings/upload",
        headers=edge_hdr,
        data={
            "stream_key": cam_a.stream_key,
            "started_at": t_seg2.isoformat(),
            "ended_at": (t_seg2 + timedelta(minutes=5)).isoformat(),
            "finalize": "true",
        },
        files={"file": ("seg2.mp4", _valid_mp4(b"S2"), "video/mp4")},
    ).json()
    boundary_ev = client.post(
        "/api/v1/surveillance/edge/events",
        headers=edge_hdr,
        json={
            "stream_key": cam_a.stream_key,
            "event_type": "drawer_open",
            "severity": "high",
            "started_at": t_seg2.isoformat(),
            "ended_at": (t_seg2 + timedelta(seconds=3)).isoformat(),
            "request_clip": False,
        },
    ).json()
    assert boundary_ev["event"]["recording_id"] == seg2["id"]
    assert boundary_ev["event"]["alert_offset_seconds"] == 0.0

    # Age seg1 past retention and verify purge expires seg1 + linked ev_row
    rec1_row = db.query(VideoRecording).filter(VideoRecording.id == seg1["id"]).first()
    rec1_row.created_at = datetime.now(timezone.utc) - timedelta(days=40)
    db.commit()

    purge = clip_retention_service.purge_expired_clips(db, btq_a.id, retention_days=30)
    assert purge["recordings_expired"] == 1
    assert purge["recording_files_deleted"] == 1
    db.refresh(rec1_row)
    db.refresh(ev_row)
    assert rec1_row.status == "expired"
    assert rec1_row.storage_key is None
    assert ev_row.clip_status == "expired"
    # seg2 remains ready
    rec2_row = db.query(VideoRecording).filter(VideoRecording.id == seg2["id"]).first()
    assert rec2_row.status == "ready"
