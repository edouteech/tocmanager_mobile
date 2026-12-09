import json
from pathlib import Path

import httpx
import pytest

from edge.agent.api_client import TocManagerEdgeClient
from edge.agent.clip_extractor import ClipExtractor, has_mp4_signature
from edge.agent.config import EdgeAgentConfig
from edge.agent.frigate_bridge import translate_frigate_mqtt_event
from edge.agent.worker import EdgeAgentWorker


def _valid_mp4(size: int = 1024) -> bytes:
    return b"\x00\x00\x00\x18ftypmp42" + (b"Z" * size)


def test_edge_agent_config_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("TOCMANAGER_API_URL", "https://api.example.com/api/v1/")
    monkeypatch.setenv("EDGE_NODE_TOKEN", "tm_edge_btq_secret")
    monkeypatch.setenv("EDGE_ALLOWED_LABELS", "person, handbag")
    monkeypatch.setenv("SAMPLE_VIDEOS_DIR", str(tmp_path))
    monkeypatch.setenv("EDGE_REQUIRE_ZONES", "true")
    monkeypatch.setenv("EDGE_MQTT_TOPIC", "frigate/custom_events")

    cfg = EdgeAgentConfig.from_env()
    assert cfg.api_url == "https://api.example.com/api/v1"
    assert cfg.edge_token == "tm_edge_btq_secret"
    assert cfg.allowed_labels == ("person", "handbag")
    assert cfg.sample_videos_dir == tmp_path
    assert cfg.require_zones is True
    assert cfg.mqtt_topic == "frigate/custom_events"


def test_clip_extractor_uses_frigate_then_sample_fallback(tmp_path):
    sample = tmp_path / "akp_caisse_1.mp4"
    sample.write_bytes(_valid_mp4(512))

    def handler_ok(request: httpx.Request) -> httpx.Response:
        assert "/api/akp_caisse_1/start/" in str(request.url)
        return httpx.Response(200, content=_valid_mp4(256))

    extractor_frigate = ClipExtractor(
        frigate_url="http://frigate:5000",
        sample_videos_dir=tmp_path,
        http_client=httpx.Client(transport=httpx.MockTransport(handler_ok)),
    )
    clip = extractor_frigate.extract_clip(
        "akp_caisse_1", "2026-12-08T10:00:00Z", "2026-12-08T10:00:30Z"
    )
    assert len(clip) == len(_valid_mp4(256))
    assert has_mp4_signature(clip)

    def handler_404(_: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    extractor_fallback = ClipExtractor(
        frigate_url="http://frigate:5000",
        sample_videos_dir=tmp_path,
        http_client=httpx.Client(transport=httpx.MockTransport(handler_404)),
    )
    fallback_clip = extractor_fallback.extract_clip(
        "akp_caisse_1", "2026-12-08T10:00:00Z", "2026-12-08T10:00:30Z"
    )
    assert len(fallback_clip) == len(_valid_mp4(512))

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    extractor_empty = ClipExtractor(
        frigate_url="http://frigate:5000",
        sample_videos_dir=empty_dir,
        http_client=httpx.Client(transport=httpx.MockTransport(handler_404)),
    )
    with pytest.raises(RuntimeError):
        extractor_empty.extract_clip("akp_caisse_1", "2026-12-08T10:00:00Z", "2026-12-08T10:00:30Z")


def test_translate_frigate_mqtt_event_filters_and_maps():
    assert translate_frigate_mqtt_event("not-json") is None
    assert translate_frigate_mqtt_event(json.dumps({"type": "update", "after": {"label": "person", "score": 0.9, "camera": "cam1"}})) is None
    assert translate_frigate_mqtt_event(json.dumps({"type": "new", "after": {"label": "car", "score": 0.95, "camera": "cam1"}})) is None
    assert translate_frigate_mqtt_event(json.dumps({"type": "new", "after": {"label": "person", "score": 0.3, "camera": "cam1"}})) is None

    payload = json.dumps({
        "type": "new",
        "after": {
            "id": "1733700000.123-abc",
            "camera": "akp_caisse_1",
            "label": "person",
            "top_score": 0.89,
            "start_time": 1733700000,
            "end_time": 1733700018,
            "entered_zones": ["zone_caisse"],
        },
    })
    ev = translate_frigate_mqtt_event(payload)
    assert ev is not None
    assert ev["stream_key"] == "akp_caisse_1"
    assert ev["event_type"] == "drawer_open"
    assert ev["severity"] == "high"
    assert ev["external_event_id"] == "1733700000.123-abc"
    assert ev["request_clip"] is True


def test_edge_agent_worker_processes_uploads_and_failures(tmp_path):
    good_clip = tmp_path / "cam_ok.mp4"
    good_clip.write_bytes(_valid_mp4(128))
    calls = []

    def api_handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        if request.url.path.endswith("/edge/cameras"):
            return httpx.Response(200, json=[{"id": "c1", "stream_key": "cam_ok"}])
        if request.url.path.endswith("/edge/heartbeat"):
            return httpx.Response(200, json={"updated_cameras": 1, "status": "online"})
        if request.url.path.endswith("/edge/clip-requests"):
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "req-ok",
                        "stream_key": "cam_ok",
                        "window_start": "2026-12-08T10:00:00Z",
                        "window_end": "2026-12-08T10:00:20Z",
                    },
                    {
                        "id": "req-fail",
                        "stream_key": "cam_missing",
                        "window_start": "2026-12-08T10:00:00Z",
                        "window_end": "2026-12-08T10:00:20Z",
                    },
                ],
            )
        if request.url.path.endswith("/upload"):
            return httpx.Response(200, json={"clip_status": "ready"})
        if request.url.path.endswith("/fail"):
            return httpx.Response(200, json={"status": "failed"})
        return httpx.Response(404)

    class SelectiveExtractor(ClipExtractor):
        def extract_clip(self, stream_key: str, window_start: str, window_end: str) -> bytes:
            if stream_key == "cam_missing":
                raise RuntimeError("Source indisponible")
            return Path(good_clip).read_bytes()

    cfg = EdgeAgentConfig(
        api_url="http://api.local/api/v1",
        edge_token="tm_edge_btq_123",
        clip_max_retries=1,
    )
    api_cli = TocManagerEdgeClient(
        cfg.api_url,
        cfg.edge_token,
        client=httpx.Client(transport=httpx.MockTransport(api_handler)),
    )
    worker = EdgeAgentWorker(cfg, api_client=api_cli, clip_extractor=SelectiveExtractor())

    assert worker.run_heartbeat_once() == 1
    assert worker.process_pending_clips_once() == 1
    assert ("POST", "/api/v1/surveillance/edge/clip-requests/req-ok/upload") in calls
    assert ("POST", "/api/v1/surveillance/edge/clip-requests/req-fail/fail") in calls


def test_edge_agent_worker_retries_before_reporting_fail(tmp_path):
    good_clip = tmp_path / "cam_retry.mp4"
    good_clip.write_bytes(_valid_mp4(128))
    calls = []
    attempt_map = {"req-recover": 0}

    def api_handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        if request.url.path.endswith("/edge/clip-requests"):
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "req-recover",
                        "stream_key": "cam_recover",
                        "window_start": "2026-12-08T10:00:00Z",
                        "window_end": "2026-12-08T10:00:20Z",
                    },
                    {
                        "id": "req-dead",
                        "stream_key": "cam_dead",
                        "window_start": "2026-12-08T10:00:00Z",
                        "window_end": "2026-12-08T10:00:20Z",
                    },
                ],
            )
        if request.url.path.endswith("/upload"):
            return httpx.Response(200, json={"clip_status": "ready"})
        if request.url.path.endswith("/fail"):
            return httpx.Response(200, json={"status": "failed"})
        return httpx.Response(404)

    class FlakyExtractor(ClipExtractor):
        def extract_clip(self, stream_key: str, window_start: str, window_end: str) -> bytes:
            if stream_key == "cam_recover":
                attempt_map["req-recover"] += 1
                if attempt_map["req-recover"] == 1:
                    raise RuntimeError("Transient RTSP glitch")
                return Path(good_clip).read_bytes()
            raise RuntimeError("Camera offline")

    cfg = EdgeAgentConfig(
        api_url="http://api.local/api/v1",
        edge_token="tm_edge_btq_123",
        clip_max_retries=2,
    )
    api_cli = TocManagerEdgeClient(
        cfg.api_url,
        cfg.edge_token,
        client=httpx.Client(transport=httpx.MockTransport(api_handler)),
    )
    worker = EdgeAgentWorker(cfg, api_client=api_cli, clip_extractor=FlakyExtractor())

    # First pass: both fail once -> neither reports /fail yet
    assert worker.process_pending_clips_once() == 0
    assert ("POST", "/api/v1/surveillance/edge/clip-requests/req-dead/fail") not in calls

    # Second pass: req-recover succeeds and uploads; req-dead hits max_retries=2 and reports /fail
    assert worker.process_pending_clips_once() == 1
    assert ("POST", "/api/v1/surveillance/edge/clip-requests/req-recover/upload") in calls
    assert ("POST", "/api/v1/surveillance/edge/clip-requests/req-recover/fail") not in calls
    assert ("POST", "/api/v1/surveillance/edge/clip-requests/req-dead/fail") in calls


def test_frigate_listener_applies_per_camera_cooldown():
    from edge.agent.frigate_bridge import FrigateMqttListener

    now = [100.0]
    forwarded = []

    listener = FrigateMqttListener(
        host="mosquitto",
        port=1883,
        on_event=forwarded.append,
        cooldown_seconds=30.0,
        clock=lambda: now[0],
    )

    def make_payload(cam: str, evt_id: str) -> str:
        return json.dumps({
            "type": "new",
            "after": {
                "id": evt_id,
                "camera": cam,
                "label": "person",
                "top_score": 0.85,
                "start_time": 1733700000,
                "end_time": 1733700005,
                "entered_zones": [],
            },
        })

    assert listener.handle_raw_payload(make_payload("cam1", "e1")) is True
    now[0] = 110.0
    assert listener.handle_raw_payload(make_payload("cam1", "e2")) is False
    assert listener.handle_raw_payload(make_payload("cam2", "e3")) is True
    now[0] = 130.0
    assert listener.handle_raw_payload(make_payload("cam1", "e4")) is True
    assert [ev["external_event_id"] for ev in forwarded] == ["e1", "e3", "e4"]


def test_translate_frigate_zone_filtering_and_classification():
    from edge.agent.frigate_bridge import FrigateMqttListener

    def make_zone_payload(cam: str, evt_id: str, zones: list[str], score: float = 0.82) -> str:
        return json.dumps({
            "type": "new",
            "after": {
                "id": evt_id,
                "camera": cam,
                "label": "person",
                "top_score": score,
                "start_time": 1733700000,
                "end_time": 1733700010,
                "entered_zones": zones,
            },
        })

    out_of_zone = make_zone_payload("akp_caisse_1", "evt-empty", [])
    assert translate_frigate_mqtt_event(out_of_zone, require_zones=True) is None
    assert translate_frigate_mqtt_event(out_of_zone, require_zones=False) is not None

    reserve_ev = translate_frigate_mqtt_event(
        make_zone_payload("akp_reserve_1", "evt-res", ["zone_reserve"], score=0.72),
        require_zones=True,
    )
    assert reserve_ev is not None
    assert reserve_ev["event_type"] == "intrusion"
    assert reserve_ev["severity"] == "high"

    stock_ev = translate_frigate_mqtt_event(
        make_zone_payload("akp_stock_1", "evt-stk", ["Zone_Stock_Fond"], score=0.72),
        require_zones=True,
    )
    assert stock_ev is not None
    assert stock_ev["event_type"] == "intrusion"
    assert stock_ev["severity"] == "high"

    forwarded = []
    now = [200.0]
    listener = FrigateMqttListener(
        host="mosquitto",
        port=1883,
        on_event=forwarded.append,
        cooldown_seconds=30.0,
        require_zones=True,
        topic="frigate/custom",
        clock=lambda: now[0],
    )
    assert listener.topic == "frigate/custom"
    # Out-of-zone event is ignored and must NOT trigger per-camera cooldown
    assert listener.handle_raw_payload(make_zone_payload("akp_caisse_1", "e-out", [])) is False
    now[0] = 201.0
    assert listener.handle_raw_payload(make_zone_payload("akp_caisse_1", "e-in", ["zone_caisse"])) is True
    assert len(forwarded) == 1
    assert forwarded[0]["event_type"] == "drawer_open"
    assert forwarded[0]["severity"] == "high"
