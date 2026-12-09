from datetime import datetime, timedelta, timezone
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import httpx

from app.models import Camera, VideoEvent
from app.services import clip_analysis_service, video_storage_service


class _StubProvider:
    def __init__(self, reply: str | None = None, exc: Exception | None = None) -> None:
        self.reply = reply
        self.exc = exc
        self.calls = 0

    def analyze_clip(self, mp4_bytes: bytes, prompt: str, timeout_s: int) -> str:
        self.calls += 1
        if self.exc is not None:
            raise self.exc
        return self.reply or ""


def _create_ready_event(env, tmp_path, monkeypatch, payload_size: int = 1024):
    monkeypatch.setattr(video_storage_service.settings, "LOCAL_UPLOAD_DIR", str(tmp_path / "clips"))
    monkeypatch.setattr(video_storage_service.settings, "S3_BUCKET", None)
    db = env["db"]
    btq_a = env["boutique_a"]
    mag_a1 = env["magasin_a1"]
    cam = Camera(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        name="Caisse VLM",
        location="caisse",
        stream_key=f"cam_vlm_{uuid.uuid4().hex[:6]}",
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
        metadata_json={"ticket_number": "VNT-1", "refunded_amount": 15000},
        clip_status="requested",
    )
    db.add(ev)
    db.flush()

    mp4_bytes = b"\x00\x00\x00\x18ftypmp42" + (b"B" * payload_size)
    key = video_storage_service.store_video_clip(mp4_bytes, "video/mp4", btq_a.id, ev.id)
    ev.clip_storage_key = key
    ev.clip_status = "ready"
    db.commit()
    return ev


def test_parse_vlm_response_handles_fences_clamping_and_malformed():
    fenced = '```json\n{"summary": "Ouverture tiroir hors vente", "confidence": 135, "category": "anomalie_caisse"}\n```'
    res = clip_analysis_service.parse_vlm_response(fenced)
    assert res is not None
    assert res.confidence == 100
    assert res.category == "anomalie_caisse"

    unknown_cat = clip_analysis_service.parse_vlm_response('{"summary": "RAS", "confidence": -5, "category": "other"}')
    assert unknown_cat is not None
    assert unknown_cat.confidence == 0
    assert unknown_cat.category == "ras"

    assert clip_analysis_service.parse_vlm_response("pas du json du tout") is None


def test_vlm_worker_success_malformed_disabled_oversize_and_timeout(multi_tenant_env, tmp_path, monkeypatch):
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    ev = _create_ready_event(multi_tenant_env, tmp_path, monkeypatch, payload_size=1024)

    # 1. Feature flag disabled -> 0 provider calls
    monkeypatch.setattr(clip_analysis_service.settings, "SURVEILLANCE_VLM_ENABLED", False)
    disabled_stub = _StubProvider('{"summary": "x", "confidence": 50, "category": "ras"}')
    assert clip_analysis_service.analyze_video_event_clip(ev.id, btq_a.id, provider=disabled_stub, db_session=db) is None
    assert disabled_stub.calls == 0

    # 2. Malformed JSON -> graceful None, ai_confidence remains None, clip_status stays ready
    monkeypatch.setattr(clip_analysis_service.settings, "SURVEILLANCE_VLM_ENABLED", True)
    bad_stub = _StubProvider("not-json")
    assert clip_analysis_service.analyze_video_event_clip(ev.id, btq_a.id, provider=bad_stub, db_session=db) is None
    db.refresh(ev)
    assert ev.ai_confidence is None
    assert ev.clip_status == "ready"

    # 3. Timeout exception -> graceful None, clip_status stays ready
    timeout_stub = _StubProvider(exc=httpx.TimeoutException("timeout"))
    assert clip_analysis_service.analyze_video_event_clip(ev.id, btq_a.id, provider=timeout_stub, db_session=db) is None
    db.refresh(ev)
    assert ev.clip_status == "ready"

    # 4. Clip exceeds SURVEILLANCE_VLM_MAX_MB -> skipped before provider call
    ev_big = _create_ready_event(multi_tenant_env, tmp_path, monkeypatch, payload_size=(1024 * 1024 + 128))
    monkeypatch.setattr(clip_analysis_service.settings, "SURVEILLANCE_VLM_MAX_MB", 1)
    size_stub = _StubProvider('{"summary": "ignored", "confidence": 90, "category": "intrusion"}')
    assert clip_analysis_service.analyze_video_event_clip(ev_big.id, btq_a.id, provider=size_stub, db_session=db) is None
    assert size_stub.calls == 0
    monkeypatch.setattr(clip_analysis_service.settings, "SURVEILLANCE_VLM_MAX_MB", 20)

    # 5. Valid JSON updates VideoEvent
    ok_stub = _StubProvider('{"summary": "Prélèvement sans client", "confidence": 88, "category": "anomalie_caisse"}')
    out = clip_analysis_service.analyze_video_event_clip(ev.id, btq_a.id, provider=ok_stub, db_session=db)
    assert out is not None
    db.refresh(ev)
    assert ev.ai_summary == "Prélèvement sans client"
    assert ev.ai_confidence == 88
    assert ev.ai_category == "anomalie_caisse"


def test_cli_analyze_clip_mock(tmp_path):
    clip_file = tmp_path / "sample.mp4"
    clip_file.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"C" * 512)
    backend_dir = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(backend_dir)
    env["DATABASE_URL"] = f"sqlite:///{tmp_path / 'cli_vlm.db'}"

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli",
            "analyze-clip",
            "--file",
            str(clip_file),
            "--event-type",
            "sale_refund",
            "--context",
            '{"amount": 15000}',
            "--provider",
            "mock",
        ],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    data = json.loads(proc.stdout.strip())
    assert data["confidence"] == 82
    assert data["category"] == "anomalie_caisse"
