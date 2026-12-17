from datetime import datetime, timedelta, timezone

import httpx

from app.core.config import settings
from app.core.security import get_password_hash
from app.models import (
    BoutiqueUserMembership,
    Camera,
    EmployeeFaceReference,
    StoreSetting,
    UniformReference,
    User,
    VideoEvent,
)
from app.services import alert_analysis_pipeline, video_storage_service
from app.services.face_embedder import DetectedFace
from app.services.face_recognition_service import FACE_SETTING_KEY


def test_pre_vlm_recognition_persisted_when_vlm_times_out(multi_tenant_env, tmp_path, monkeypatch):
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    mag_a1 = multi_tenant_env["magasin_a1"]
    merchant = multi_tenant_env["merchant"]

    monkeypatch.setattr(video_storage_service.settings, "LOCAL_UPLOAD_DIR", str(tmp_path / "clips"))
    monkeypatch.setattr(video_storage_service.settings, "S3_BUCKET", None)
    monkeypatch.setattr(settings, "SURVEILLANCE_VLM_ENABLED", True)

    cam = Camera(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        name="Cam Caisse",
        stream_key="cam_069",
        is_active=True,
    )
    db.add(cam)
    db.flush()

    staff = User(
        username="emp_069",
        email="emp069@test.local",
        full_name="Moussa Diallo",
        hashed_password=get_password_hash("Secret123!"),
        role="cashier",
        permissions=["sales.create"],
        is_active=True,
    )
    db.add(staff)
    db.flush()
    db.add(BoutiqueUserMembership(boutique_id=btq_a.id, user_id=staff.id, role="cashier", assigned_magasin_ids=[mag_a1.id], is_active=True))
    db.add(StoreSetting(boutique_id=btq_a.id, key=FACE_SETTING_KEY, value="true"))
    db.add(
        EmployeeFaceReference(
            boutique_id=btq_a.id,
            user_id=staff.id,
            embedding_json=[1.0, 0.0, 0.0, 0.0],
            model_name="insightface:buffalo_s",
            quality_score=0.95,
            consent_recorded_by_user_id=merchant.id,
        )
    )
    db.add(
        UniformReference(
            boutique_id=btq_a.id,
            label="Polo Bleu",
            angle="front",
            image_storage_key="boutiques/a/uniforms/p.png",
            image_url="/p.png",
            embedding_json=[0.0, 1.0, 0.0, 0.0],
            model_name="http-local-uniform",
            created_by_user_id=merchant.id,
        )
    )

    clip_key = video_storage_service.store_video_clip(
        b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 64,
        "video/mp4",
        btq_a.id,
        "ev-069",
    )
    t0 = datetime.now(timezone.utc) - timedelta(seconds=10)
    ev = VideoEvent(
        id="ev-069",
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        camera_id=cam.id,
        source="edge",
        event_type="intrusion",
        severity="high",
        started_at=t0,
        ended_at=t0 + timedelta(seconds=5),
        clip_status="ready",
        clip_storage_key=clip_key,
        review_status="pending",
    )
    db.add(ev)
    db.commit()

    class StubUniformEmbedder:
        model_name = "stub-uniform"

        def extract_embedding(self, _bytes: bytes):
            return [0.0, 1.0, 0.0, 0.0]

    class StubFaceBackend:
        model_name = "stub-face"

        def detect_and_embed_faces(self, _bytes: bytes):
            return [DetectedFace(bbox=(0, 0, 50, 50), embedding=[1.0, 0.0, 0.0, 0.0], quality_score=0.95)]

    class TimeoutVlmProvider:
        def analyze_frames(self, _frames, _prompt, timeout_s=45):
            raise httpx.ReadTimeout("Ollama timed out")

    res = alert_analysis_pipeline.analyze_video_event_pipeline(
        "ev-069",
        btq_a.id,
        provider=TimeoutVlmProvider(),
        db_session=db,
        frame_extractor=lambda _b, _ts: [b"fake-jpeg-frame"],
        uniform_embedder=StubUniformEmbedder(),
        face_backend=StubFaceBackend(),
    )
    assert res is None

    db.expire_all()
    refreshed = db.query(VideoEvent).filter(VideoEvent.id == "ev-069").first()
    assert refreshed.uniform_detected is True
    assert refreshed.uniform_confidence == 1.0
    assert refreshed.detected_employee_ids == [staff.id]
    assert refreshed.detected_employee_names == ["Moussa Diallo"]
    assert refreshed.ai_summary is None
