from datetime import datetime, timedelta, timezone
import json
import os
import time

import httpx

from edge.agent.api_client import TocManagerEdgeClient
from edge.agent.config import EdgeAgentConfig
from edge.agent.continuous_recorder import ContinuousRecordingManager
from edge.agent.frigate_bridge import FrigateMqttListener, translate_frigate_mqtt_event
from edge.agent.worker import EdgeAgentWorker


def _mp4(tag: bytes = b"REC") -> bytes:
    return b"\x00\x00\x00\x18ftypmp42" + tag * 64


def test_continuous_mode_config_and_mqtt_timestamp(monkeypatch):
    monkeypatch.setenv("TOCMANAGER_API_URL", "https://api.example.com/api/v1")
    monkeypatch.setenv("EDGE_NODE_TOKEN", "tm_edge_btq_123")
    monkeypatch.delenv("EDGE_RECORDING_MODE", raising=False)
    cfg = EdgeAgentConfig.from_env()
    assert cfg.recording_mode == "continuous"

    payload = json.dumps({
        "type": "new",
        "after": {
            "id": "fr-001",
            "camera": "akp_caisse_1",
            "label": "person",
            "top_score": 0.91,
            "start_time": 1733700000,
            "end_time": 1733700012,
            "entered_zones": ["zone_caisse"],
        },
    })
    ev = translate_frigate_mqtt_event(payload, request_clip=False)
    assert ev is not None
    assert ev["request_clip"] is False
    assert ev["alert_timestamp"] == ev["started_at"]

    forwarded = []
    listener = FrigateMqttListener(
        host="mosquitto",
        port=1883,
        on_event=forwarded.append,
        request_clip=False,
    )
    assert listener.handle_raw_payload(payload) is True
    assert forwarded[0]["request_clip"] is False
    assert forwarded[0]["alert_timestamp"] == forwarded[0]["started_at"]


def test_continuous_recorder_progressive_and_multi_segment_sync(tmp_path):
    cam_dir = tmp_path / "akp_caisse_1"
    cam_dir.mkdir(parents=True)
    seg_a = cam_dir / "001.mp4"
    seg_b = cam_dir / "002.mp4"
    seg_a.write_bytes(_mp4(b"A1"))

    uploads = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/surveillance/edge/recordings/upload")
        body = request.read()
        uploads.append({
            "finalize": b'name="finalize"\r\n\r\ntrue' in body,
            "has_rec_id": b'name="recording_id"' in body,
            "size": len(body),
        })
        return httpx.Response(200, json={"id": f"rec-{len(uploads)}", "status": "recording"})

    client = TocManagerEdgeClient(
        "http://api.local/api/v1",
        "tm_edge_btq_123",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    mgr = ContinuousRecordingManager(recordings_dir=tmp_path, segment_seconds=120)

    t0 = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)
    # 1. Progressive chunk
    res1 = mgr.sync_file(client, "akp_caisse_1", seg_a, t0, finalize=False)
    assert res1 is not None
    assert uploads[-1]["finalize"] is False
    assert uploads[-1]["has_rec_id"] is False

    # 2. Unchanged file -> skipped
    assert mgr.sync_file(client, "akp_caisse_1", seg_a, t0, finalize=False) is None

    # 3. File grows -> re-uses recording_id
    seg_a.write_bytes(_mp4(b"A2") + b"X" * 128)
    res2 = mgr.sync_file(client, "akp_caisse_1", seg_a, t0, finalize=False)
    assert res2 is not None
    assert uploads[-1]["has_rec_id"] is True
    assert uploads[-1]["finalize"] is False

    # 4. Second newer file arrives -> sync_once finalizes seg_a and uploads seg_b as in-progress
    seg_b.write_bytes(_mp4(b"B1"))
    now = time.time()
    os.utime(seg_a, (now - 300, now - 300))
    os.utime(seg_b, (now, now))

    cfg = EdgeAgentConfig(
        api_url="http://api.local/api/v1",
        edge_token="tm_edge_btq_123",
        recording_mode="continuous",
        recordings_dir=tmp_path,
        recording_segment_seconds=120,
    )
    worker = EdgeAgentWorker(cfg, api_client=client, continuous_recorder=mgr)
    count = worker.sync_recordings_once()
    assert count == 2
    assert uploads[-2]["finalize"] is True
    assert uploads[-1]["finalize"] is False
