from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import threading
import time
import uuid

import httpx
from PIL import Image, ImageDraw

from app.core.security import get_password_hash
from app.models import (
    BoutiqueUserMembership,
    Camera,
    EmployeeFaceReference,
    StoreSetting,
    UniformReference,
    User,
    VideoEvent,
    VideoRecording,
)
from app.services import (
    alert_analysis_pipeline,
    clip_analysis_service,
    video_frame_extractor,
    video_recording_storage,
    video_storage_service,
    vlm_providers,
)
from app.services.face_embedder import DetectedFace
from app.services.uniform_embedder import l2_normalize


def _make_jpeg(rgb: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (96, 96), color=rgb)
    draw = ImageDraw.Draw(img)
    draw.rectangle((20, 20, 76, 76), fill=(255 - rgb[0], rgb[1], 40))
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_compute_frame_timestamps_clamping_and_deduplication():
    # Near start of segment (t < 2s) clamps cleanly to >= 0.0 and never goes negative
    ts_edge = video_frame_extractor.compute_frame_timestamps(0.5, frames_count=3, step_seconds=2.0)
    assert ts_edge == [0.0, 0.5, 2.5]
    assert all(t >= 0.0 for t in ts_edge)

    ts_zero = video_frame_extractor.compute_frame_timestamps(0.0, frames_count=3, step_seconds=2.0)
    assert ts_zero == [0.0, 2.0]

    ts_capped = video_frame_extractor.compute_frame_timestamps(
        29.0, frames_count=3, step_seconds=2.0, max_duration=30.0
    )
    assert ts_capped == [27.0, 29.0, 30.0]


def test_local_ollama_and_openai_providers_mock_and_resilience():
    captured = {}

    def ollama_handler(request: httpx.Request) -> httpx.Response:
        captured["ollama_url"] = str(request.url)
        body = json.loads(request.read().decode("utf-8"))
        captured["ollama_body"] = body
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps(
                        {
                            "summary": "Employé identifié devant la caisse.",
                            "confidence": 91,
                            "category": "ras",
                        }
                    )
                }
            },
        )

    ollama = vlm_providers.OllamaVlmProvider(
        base_url="http://localhost:11434",
        model="qwen2.5vl:3b",
        client=httpx.Client(transport=httpx.MockTransport(ollama_handler)),
    )
    reply = ollama.analyze_frames([_make_jpeg((10, 90, 200))], "Analyse POS", timeout_s=15)
    parsed_ollama = clip_analysis_service.parse_vlm_response(reply)
    assert parsed_ollama is not None
    assert parsed_ollama.summary == "Employé identifié devant la caisse."
    assert parsed_ollama.confidence == 91
    assert captured["ollama_url"].endswith("/api/chat")
    assert captured["ollama_body"]["format"] == "json"
    assert len(captured["ollama_body"]["messages"][0]["images"]) == 1

    def offline_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    offline_ollama = vlm_providers.OllamaVlmProvider(
        base_url="http://localhost:11434",
        model="qwen2.5vl:3b",
        client=httpx.Client(transport=httpx.MockTransport(offline_handler)),
    )
    assert (
        alert_analysis_pipeline.analyze_video_event_pipeline.__name__
        == "analyze_video_event_pipeline"
    )
    try:
        offline_ollama.analyze_frames([_make_jpeg((10, 90, 200))], "Analyse POS", timeout_s=5)
        raise AssertionError("Expected ConnectError")
    except httpx.ConnectError:
        pass

    def openai_handler(request: httpx.Request) -> httpx.Response:
        captured["openai_url"] = str(request.url)
        captured["openai_body"] = json.loads(request.read().decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"summary": "Tiroir ouvert sans vente", "confidence": 85, "category": "anomalie_caisse"}'
                        }
                    }
                ]
            },
        )

    local_oai = vlm_providers.LocalOpenAiVlmProvider(
        base_url="http://localhost:8080",
        model="qwen2.5-vl-3b",
        client=httpx.Client(transport=httpx.MockTransport(openai_handler)),
    )
    oai_reply = local_oai.analyze_frames([_make_jpeg((200, 30, 30))], "Analyse POS", timeout_s=15)
    assert "Tiroir ouvert" in oai_reply
    assert captured["openai_url"].endswith("/v1/chat/completions")
    assert captured["openai_body"]["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_pre_vlm_suppression_enrichment_recording_source_and_concurrency_1(
    multi_tenant_env, tmp_path, monkeypatch
):
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    mag_a1 = multi_tenant_env["magasin_a1"]

    monkeypatch.setattr(video_storage_service.settings, "LOCAL_UPLOAD_DIR", str(tmp_path / "media"))
    monkeypatch.setattr(video_storage_service.settings, "S3_BUCKET", None)
    monkeypatch.setattr(alert_analysis_pipeline.settings, "SURVEILLANCE_VLM_ENABLED", True)
    monkeypatch.setattr(alert_analysis_pipeline.settings, "SURVEILLANCE_VLM_CONCURRENCY", 1)

    cam = Camera(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        name="Caisse Centrale",
        location="caisse",
        stream_key=f"cam_{uuid.uuid4().hex[:6]}",
        zones_config={
            "suppress_alert_on_known_employee": True,
            "face_exempt_zones": ["zone_caisse"],
            "suppress_alert_on_uniform": True,
            "uniform_exempt_zones": ["zone_caisse"],
        },
        is_active=True,
    )
    db.add(cam)
    db.flush()

    now = datetime.now(timezone.utc)
    rec = VideoRecording(
        id=str(uuid.uuid4()),
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        camera_id=cam.id,
        started_at=now - timedelta(seconds=120),
        ended_at=now,
        duration_seconds=120.0,
        status="ready",
    )
    rec.storage_key = video_recording_storage.store_recording_bytes(
        b"\x00\x00\x00\x18ftypmp42" + b"M" * 512,
        "video/mp4",
        btq_a.id,
        cam.id,
        rec.id,
    )
    db.add(rec)

    emp = User(
        username="awa_caisse",
        email="awa@test.local",
        full_name="Awa S.",
        hashed_password=get_password_hash("Secret123!"),
        role="cashier",
        is_active=True,
    )
    db.add(emp)
    db.flush()
    db.add(BoutiqueUserMembership(boutique_id=btq_a.id, user_id=emp.id, role="cashier", assigned_magasin_ids=[mag_a1.id]))
    db.add(StoreSetting(boutique_id=btq_a.id, key="surveillance_face_recognition_enabled", value="true"))
    vec_emp = l2_normalize([1.0, 0.0, 0.0, 0.0])
    db.add(
        EmployeeFaceReference(
            boutique_id=btq_a.id,
            user_id=emp.id,
            embedding_json=vec_emp,
            model_name="stub-face",
            quality_score=0.98,
        )
    )
    db.add(
        UniformReference(
            boutique_id=btq_a.id,
            label="Polo Bleu",
            angle="front",
            image_storage_key="u.png",
            image_url="/u.png",
            embedding_json=vec_emp,
            model_name="stub-uniform",
        )
    )

    # Event 1: In exempt zone_caisse -> suppressed BEFORE calling VLM (0 VLM calls!)
    ev_suppressed = VideoEvent(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        camera_id=cam.id,
        recording_id=rec.id,
        alert_timestamp=now - timedelta(seconds=60),
        alert_offset_seconds=60.0,
        source="edge",
        event_type="drawer_open",
        severity="high",
        started_at=now - timedelta(seconds=60),
        ended_at=now - timedelta(seconds=55),
        metadata_json={"frigate_zones": ["zone_caisse"]},
        clip_status="ready",
        review_status="pending",
    )
    # Event 2: In non-exempt zone_rayon -> NOT suppressed, VLM called WITH enriched context!
    ev_enriched = VideoEvent(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        camera_id=cam.id,
        recording_id=rec.id,
        alert_timestamp=now - timedelta(seconds=30),
        alert_offset_seconds=90.0,
        source="edge",
        event_type="suspicious_gesture",
        severity="medium",
        started_at=now - timedelta(seconds=30),
        ended_at=now - timedelta(seconds=25),
        metadata_json={"frigate_zones": ["zone_rayon"]},
        clip_status="ready",
        review_status="pending",
    )
    db.add_all([ev_suppressed, ev_enriched])
    db.commit()

    class StubUniform:
        model_name = "stub-uniform"

        def extract_embedding(self, _bytes: bytes):
            return vec_emp

    class StubFace:
        model_name = "stub-face"

        def detect_and_embed_faces(self, _bytes: bytes):
            return [DetectedFace(bbox=(0, 0, 50, 50), embedding=vec_emp, quality_score=0.95)]

    class FrameVlmStub:
        def __init__(self):
            self.calls = 0
            self.prompts = []
            self.in_flight = 0
            self.max_in_flight = 0
            self._lock = threading.Lock()

        def analyze_frames(self, frames, prompt: str, timeout_s: int) -> str:
            _ = (frames, timeout_s)
            with self._lock:
                self.calls += 1
                self.prompts.append(prompt)
                self.in_flight += 1
                self.max_in_flight = max(self.max_in_flight, self.in_flight)
            time.sleep(0.05)
            with self._lock:
                self.in_flight -= 1
            return 'Voici mon analyse:\n{"summary": "Employée Awa S. en uniforme dans le rayon.", "confidence": 87, "category": "ras"}\nFin.'

        def analyze_clip(self, mp4_bytes: bytes, prompt: str, timeout_s: int) -> str:
            raise AssertionError("Should use analyze_frames instead of analyze_clip")

    vlm_stub = FrameVlmStub()
    sample_frames = [_make_jpeg((20, 80, 200)), _make_jpeg((20, 80, 200))]

    # 1. Suppressed event skips VLM completely
    res1 = alert_analysis_pipeline.analyze_video_event_pipeline(
        ev_suppressed.id,
        btq_a.id,
        provider=vlm_stub,
        db_session=db,
        frame_extractor=lambda _b, _ts: sample_frames,
        uniform_embedder=StubUniform(),
        face_backend=StubFace(),
    )
    assert res1 is None
    assert vlm_stub.calls == 0
    db.refresh(ev_suppressed)
    assert ev_suppressed.review_status == "false_positive"
    assert ev_suppressed.uniform_detected is True
    assert ev_suppressed.detected_employee_ids == [emp.id]
    assert ev_suppressed.detected_employee_names == ["Awa S."]

    # 2. Enriched event calls VLM with uniform + employee names, parses noisy 3B output
    res2 = alert_analysis_pipeline.analyze_video_event_pipeline(
        ev_enriched.id,
        btq_a.id,
        provider=vlm_stub,
        db_session=db,
        frame_extractor=lambda _b, _ts: sample_frames,
        uniform_embedder=StubUniform(),
        face_backend=StubFace(),
    )
    assert res2 is not None
    assert vlm_stub.calls == 1
    assert "Awa S." in vlm_stub.prompts[0]
    assert '"uniform_detected": true' in vlm_stub.prompts[0]
    db.refresh(ev_enriched)
    assert ev_enriched.ai_summary == "Employée Awa S. en uniforme dans le rayon."
    assert ev_enriched.ai_confidence == 87

    # 3. Verify offline local VLM inside pipeline leaves clip_status ready & ai_confidence None
    offline_vlm = vlm_providers.OllamaVlmProvider(
        base_url="http://localhost:11434",
        model="qwen2.5vl:3b",
        client=httpx.Client(
            transport=httpx.MockTransport(lambda _r: (_ for _ in ()).throw(httpx.ConnectError("offline")))
        ),
    )
    ev_offline = VideoEvent(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        camera_id=cam.id,
        recording_id=rec.id,
        alert_timestamp=now - timedelta(seconds=10),
        alert_offset_seconds=110.0,
        source="edge",
        event_type="suspicious_gesture",
        severity="medium",
        started_at=now - timedelta(seconds=10),
        ended_at=now - timedelta(seconds=5),
        metadata_json={"frigate_zones": ["zone_rayon"]},
        clip_status="ready",
        review_status="pending",
    )
    db.add(ev_offline)
    db.commit()
    res_offline = alert_analysis_pipeline.analyze_video_event_pipeline(
        ev_offline.id,
        btq_a.id,
        provider=offline_vlm,
        db_session=db,
        frame_extractor=lambda _b, _ts: sample_frames,
        uniform_embedder=StubUniform(),
        face_backend=StubFace(),
    )
    assert res_offline is None
    db.refresh(ev_offline)
    assert ev_offline.clip_status == "ready"
    assert ev_offline.ai_confidence is None

    # 4. Verify concurrency=1 semaphore serializes concurrent frame VLM calls
    sem = alert_analysis_pipeline._get_vlm_semaphore()

    def run_locked():
        with sem:
            vlm_stub.analyze_frames(sample_frames, "p", 10)

    threads = [threading.Thread(target=run_locked) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert vlm_stub.max_in_flight == 1
