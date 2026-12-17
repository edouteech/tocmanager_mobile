import base64
from io import BytesIO
import json
import math
from pathlib import Path

import httpx
from PIL import Image, ImageDraw
import pytest
import yaml

from app.core.security import get_password_hash
from app.models import BoutiqueUserMembership, EmployeeFaceReference, UniformReference, User
from app.services import face_embedder, face_recognition_service, uniform_embedder, uniform_recognition_service


def _make_png_bytes(color: tuple[int, int, int] = (20, 90, 210)) -> bytes:
    img = Image.new("RGB", (96, 96), color=(235, 235, 235))
    draw = ImageDraw.Draw(img)
    draw.rectangle((16, 16, 80, 80), fill=color)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_http_uniform_embedder_mock_transport():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "embedding": [3.0, 4.0, 0.0, 0.0],
                "model_name": "onnx:uniform-mobilenetv3",
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    embedder = uniform_embedder.HttpUniformEmbedder("http://surveillance-ai:8090/", timeout_s=10.0, client=client)
    img_bytes = _make_png_bytes()
    vec = embedder.extract_embedding(img_bytes)

    assert captured["url"] == "http://surveillance-ai:8090/uniforms/embed"
    assert captured["body"]["image_base64"] == base64.b64encode(img_bytes).decode("ascii")
    assert embedder.model_name == "onnx:uniform-mobilenetv3"
    assert math.isclose(math.sqrt(sum(v * v for v in vec)), 1.0, rel_tol=1e-4)
    assert vec == [0.6, 0.8, 0.0, 0.0]

    def empty_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"embedding": [], "model_name": "empty"})

    bad_embedder = uniform_embedder.HttpUniformEmbedder(
        "http://surveillance-ai:8090",
        client=httpx.Client(transport=httpx.MockTransport(empty_handler)),
    )
    with pytest.raises(ValueError):
        bad_embedder.extract_embedding(img_bytes)


def test_get_uniform_embedder_http_selection_and_fallback(monkeypatch):
    monkeypatch.setattr(uniform_embedder, "_CACHED_KEY", None)
    monkeypatch.setattr(uniform_embedder, "_CACHED_EMBEDDER", None)
    monkeypatch.setattr(uniform_embedder.settings, "SURVEILLANCE_UNIFORM_MODEL_PROVIDER", "http")
    monkeypatch.setattr(uniform_embedder.settings, "SURVEILLANCE_UNIFORM_HTTP_URL", "http://surveillance-ai:8090")
    monkeypatch.setattr(uniform_embedder.settings, "SURVEILLANCE_UNIFORM_TIMEOUT_S", 12.0)

    emb = uniform_embedder.get_uniform_embedder()
    assert isinstance(emb, uniform_embedder.HttpUniformEmbedder)
    assert emb.base_url == "http://surveillance-ai:8090"
    assert emb.timeout_s == 12.0

    monkeypatch.setattr(uniform_embedder.settings, "SURVEILLANCE_UNIFORM_HTTP_URL", None)
    fallback = uniform_embedder.get_uniform_embedder()
    assert isinstance(fallback, uniform_embedder.PillowTorsoUniformEmbedder)


def test_graceful_degradation_when_surveillance_ai_offline_or_timeout(multi_tenant_env, monkeypatch):
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    mag_a1 = multi_tenant_env["magasin_a1"]
    merchant = multi_tenant_env["merchant"]

    # Seed uniform reference for Boutique A
    ref = UniformReference(
        boutique_id=btq_a.id,
        label="Polo Bleu",
        angle="front",
        image_storage_key="boutiques/a/uniforms/test.png",
        image_url="/test.png",
        embedding_json=[0.6, 0.8, 0.0, 0.0],
        model_name="onnx:uniform",
        created_by_user_id=merchant.id,
    )
    db.add(ref)

    # Seed enrolled employee & enable face recognition for Boutique A
    staff = User(
        username="staff_offline_check",
        email="staff_offline@test.local",
        full_name="Awa T.",
        hashed_password=get_password_hash("Secret123!"),
        role="cashier",
        permissions=["sales.create"],
        is_active=True,
    )
    db.add(staff)
    db.flush()
    db.add(
        BoutiqueUserMembership(
            boutique_id=btq_a.id,
            user_id=staff.id,
            role="cashier",
            assigned_magasin_ids=[mag_a1.id],
            is_active=True,
        )
    )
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
    db.commit()

    client = multi_tenant_env["client"]
    hdr_a = multi_tenant_env["make_headers"](merchant, btq_a)
    assert client.patch("/api/v1/surveillance/faces/config", headers=hdr_a, json={"enabled": True}).status_code == 200

    # 1. Offline uniform HTTP microservice -> ConnectError caught gracefully
    def failing_uniform_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused")

    offline_embedder = uniform_embedder.HttpUniformEmbedder(
        "http://surveillance-ai:8090",
        client=httpx.Client(transport=httpx.MockTransport(failing_uniform_handler)),
    )
    frame_bytes = _make_png_bytes()
    u_match = uniform_recognition_service.match_uniform_for_boutique(
        db, btq_a.id, [frame_bytes], embedder=offline_embedder
    )
    assert u_match.skipped_no_refs is False
    assert u_match.detected is False
    assert u_match.confidence == 0.0

    # 2. Timeout on face HTTP microservice -> ReadTimeout caught gracefully
    def fake_httpx_post(*_args, **_kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(face_embedder.httpx, "post", fake_httpx_post)
    face_res = face_recognition_service.identify_employees_in_frames(
        db,
        btq_a.id,
        [frame_bytes],
        backend=face_embedder.HttpFaceBackend("http://surveillance-ai:8090"),
    )
    assert face_res.enabled is True
    assert face_res.total_faces_detected == 0
    assert face_res.recognized_employees == ()
    assert face_res.unknown_faces_count == 0


def test_backend_dockerfile_and_compose_surveillance_ai_structure():
    repo_root = Path(__file__).resolve().parents[2]
    dockerfile_text = (repo_root / "backend" / "Dockerfile").read_text(encoding="utf-8")
    assert "ffmpeg" in dockerfile_text

    compose_path = repo_root / "docker-compose.surveillance-ai.yml"
    assert compose_path.is_file()
    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))

    services = compose.get("services") or {}
    assert {"ollama", "ollama-init", "surveillance-ai"}.issubset(services.keys())

    for svc_name in ("ollama", "ollama-init", "surveillance-ai"):
        assert "ports" not in services[svc_name], f"{svc_name} must not expose public host ports"

    for svc_name in ("ollama", "surveillance-ai"):
        svc = services[svc_name]
        assert "healthcheck" in svc
        assert "mem_limit" in svc
        assert "cpus" in svc

    assert any("tocmanager_ollama_models:" in v for v in services["ollama"].get("volumes") or [])
    assert any("tocmanager_surveillance_ai_models:" in v for v in services["surveillance-ai"].get("volumes") or [])
    assert "qwen2.5vl:3b" in " ".join(services["ollama-init"].get("command") or [])

    volumes = compose.get("volumes") or {}
    assert "tocmanager_ollama_models" in volumes
    assert "tocmanager_surveillance_ai_models" in volumes
