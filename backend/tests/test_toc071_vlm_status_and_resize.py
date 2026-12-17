import base64
from datetime import datetime, timezone
import io
import json
from unittest.mock import MagicMock

import httpx
from PIL import Image

from app.core.config import settings
from app.models import Boutique, Camera, Magasin, VideoEvent
from app.services.alert_analysis_pipeline import analyze_video_event_pipeline
from app.services.uniform_embedder import UniformEmbedder
from app.services.vlm_providers import OllamaVlmProvider, _resize_frame_for_vlm
from tests.test_toc004_init_constraints_rls import _isolated_session


def _make_jpeg(width: int, height: int) -> bytes:
    img = Image.new("RGB", (width, height), color=(20, 120, 210))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_resize_frame_for_vlm_downscales_large_images():
    large = _make_jpeg(1920, 1080)
    resized = _resize_frame_for_vlm(large, 512)
    with Image.open(io.BytesIO(resized)) as out:
        assert max(out.width, out.height) == 512


def test_ollama_provider_sends_resized_image_and_num_predict():
    captured = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"message": {"content": '{"summary": "RAS", "confidence": 90, "category": "ras"}'}},
        )

    client = httpx.Client(transport=httpx.MockTransport(_handler))
    provider = OllamaVlmProvider(base_url="http://ollama:11434", model="moondream", client=client)

    raw_frame = _make_jpeg(1280, 720)
    reply = provider.analyze_frames([raw_frame], "Analyse", timeout_s=600)
    assert "RAS" in reply

    body = captured["body"]
    assert body["options"]["num_predict"] == int(settings.SURVEILLANCE_VLM_NUM_PREDICT)
    decoded_img = base64.b64decode(body["messages"][0]["images"][0])
    with Image.open(io.BytesIO(decoded_img)) as sent:
        assert max(sent.width, sent.height) <= int(settings.SURVEILLANCE_VLM_MAX_IMAGE_DIM)


class _DummyEmbedder(UniformEmbedder):
    def embed(self, image_bytes: bytes) -> list[float]:
        return [1.0, 0.0, 0.0]


def test_pipeline_persists_ai_status_processing_then_completed_and_failed(tmp_path, monkeypatch):
    _, db = _isolated_session(tmp_path, "toc071.db")
    try:
        boutique = Boutique(id="b-71", name="Test", slug="test-71", owner_user_id="u-71")
        mag = Magasin(id="m-71", boutique_id="b-71", name="Mag")
        cam = Camera(id="c-71", boutique_id="b-71", magasin_id="m-71", name="Cam", stream_key="cam-caisse", zones_config={})
        now = datetime.now(timezone.utc)
        ev_ok = VideoEvent(
            id="ev-ok",
            boutique_id="b-71",
            magasin_id="m-71",
            camera_id="c-71",
            event_type="drawer_open",
            severity="high",
            started_at=now,
            ended_at=now,
            clip_storage_key="dummy.mp4",
            clip_status="ready",
            metadata_json={},
        )
        ev_err = VideoEvent(
            id="ev-err",
            boutique_id="b-71",
            magasin_id="m-71",
            camera_id="c-71",
            event_type="drawer_open",
            severity="high",
            started_at=now,
            ended_at=now,
            clip_storage_key="dummy.mp4",
            clip_status="ready",
            metadata_json={},
        )
        db.add_all([boutique, mag, cam, ev_ok, ev_err])
        db.commit()

        monkeypatch.setattr(settings, "SURVEILLANCE_VLM_ENABLED", True)
        monkeypatch.setattr("app.services.alert_analysis_pipeline.read_clip_bytes", lambda key: b"fake-mp4")

        observed_mid_status = {}

        class _CheckingProvider:
            def analyze_frames(self, frames, prompt, timeout_s):
                row = db.query(VideoEvent).filter(VideoEvent.id == "ev-ok").first()
                observed_mid_status["status"] = (row.metadata_json or {}).get("ai_status")
                return '{"summary": "Employé en caisse.", "confidence": 85, "category": "ras"}'

        res = analyze_video_event_pipeline(
            "ev-ok",
            "b-71",
            provider=_CheckingProvider(),
            db_session=db,
            frame_extractor=lambda mp4, ts: [_make_jpeg(320, 240)],
            uniform_embedder=_DummyEmbedder(),
        )
        assert res is not None
        assert observed_mid_status["status"] == "processing"
        db.refresh(ev_ok)
        assert (ev_ok.metadata_json or {}).get("ai_status") == "completed"
        assert ev_ok.ai_summary == "Employé en caisse."

        failing_provider = MagicMock()
        failing_provider.analyze_frames.side_effect = httpx.ReadTimeout("timeout")
        res_err = analyze_video_event_pipeline(
            "ev-err",
            "b-71",
            provider=failing_provider,
            db_session=db,
            frame_extractor=lambda mp4, ts: [_make_jpeg(320, 240)],
            uniform_embedder=_DummyEmbedder(),
        )
        assert res_err is None
        db.refresh(ev_err)
        assert (ev_err.metadata_json or {}).get("ai_status") == "failed"
    finally:
        db.close()
