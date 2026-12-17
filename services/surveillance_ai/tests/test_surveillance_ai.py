import base64
from io import BytesIO
import math
from types import SimpleNamespace

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.config import AiServiceConfig
from app.face_engine import InsightFaceEngine
from app.main import create_app
from app.uniform_engine import UniformEngine


def _make_png_b64(color: tuple[int, int, int] = (30, 90, 210), size: tuple[int, int] = (128, 128)) -> str:
    img = Image.new("RGB", size, color=(235, 235, 235))
    draw = ImageDraw.Draw(img)
    draw.rectangle((20, 20, size[0] - 20, size[1] - 20), fill=color)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def test_health_endpoint():
    face_engine = InsightFaceEngine(model_pack="buffalo_s")
    uniform_engine = UniformEngine()
    client = TestClient(create_app(face_engine=face_engine, uniform_engine=uniform_engine))

    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["face_model"] == "insightface:buffalo_s"
    assert body["uniform_model"] == "pillow-torso-hsv-v1"
    assert body["face_engine_loaded"] is False
    assert body["uniform_engine_mode"] == "pillow_hsv"


def test_faces_embed_multiple_faces_and_empty_result():
    class MultiFaceAnalyzer:
        def get(self, _frame):
            return [
                SimpleNamespace(
                    bbox=[10.2, 20.8, 110.4, 140.1],
                    normed_embedding=[3.0, 4.0, 0.0, 0.0],
                    det_score=0.94,
                ),
                {
                    "bbox": [150, 30, 240, 130],
                    "embedding": [0.0, 5.0, 12.0, 0.0],
                    "det_score": 0.88,
                },
            ]

    client = TestClient(
        create_app(
            face_engine=InsightFaceEngine(model_pack="buffalo_s", analyzer=MultiFaceAnalyzer()),
            uniform_engine=UniformEngine(),
        )
    )
    resp = client.post("/faces/embed", json={"image_base64": _make_png_b64()})
    assert resp.status_code == 200
    data = resp.json()
    assert data["model_name"] == "insightface:buffalo_s"
    assert len(data["faces"]) == 2
    assert data["faces"][0]["bbox"] == [10, 21, 110, 140]
    assert data["faces"][0]["quality_score"] == 0.94
    norm_0 = math.sqrt(sum(v * v for v in data["faces"][0]["embedding"]))
    assert math.isclose(norm_0, 1.0, rel_tol=1e-4)

    class EmptyFaceAnalyzer:
        def get(self, _frame):
            return []

    empty_client = TestClient(
        create_app(
            face_engine=InsightFaceEngine(model_pack="buffalo_s", analyzer=EmptyFaceAnalyzer()),
            uniform_engine=UniformEngine(),
        )
    )
    empty_resp = empty_client.post("/faces/embed", json={"image_base64": _make_png_b64()})
    assert empty_resp.status_code == 200
    assert empty_resp.json() == {"faces": [], "model_name": "insightface:buffalo_s"}


def test_faces_embed_invalid_or_corrupt_image_returns_400():
    client = TestClient(
        create_app(
            face_engine=InsightFaceEngine(model_pack="buffalo_s", analyzer=SimpleNamespace(get=lambda _: [])),
            uniform_engine=UniformEngine(),
            config=AiServiceConfig(),
        )
    )

    bad_b64 = client.post("/faces/embed", json={"image_base64": "%%%not-valid-base64%%%"})
    assert bad_b64.status_code == 400

    corrupt_bytes_b64 = base64.b64encode(b"this-is-not-a-valid-image").decode("ascii")
    corrupt_resp = client.post("/faces/embed", json={"image_base64": corrupt_bytes_b64})
    assert corrupt_resp.status_code == 400


def test_uniforms_embed_pillow_fallback_mocked_onnx_and_corrupt_400(tmp_path):
    # 1. Default Pillow HSV fallback mode
    client = TestClient(
        create_app(
            face_engine=InsightFaceEngine(model_pack="buffalo_s"),
            uniform_engine=UniformEngine(),
        )
    )
    resp = client.post("/uniforms/embed", json={"image_base64": _make_png_b64()})
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["model_name"] == "pillow-torso-hsv-v1"
    assert len(payload["embedding"]) == 80
    norm = math.sqrt(sum(v * v for v in payload["embedding"]))
    assert math.isclose(norm, 1.0, rel_tol=1e-4)

    # 2. Corrupt image -> 400
    corrupt = base64.b64encode(b"broken-image-bytes").decode("ascii")
    assert client.post("/uniforms/embed", json={"image_base64": corrupt}).status_code == 400

    # 3. Mocked ONNX Runtime session
    fake_onnx_file = tmp_path / "uniform_osnet.onnx"
    fake_onnx_file.write_bytes(b"mock-onnx")

    class FakeOnnxSession:
        def get_inputs(self):
            return [SimpleNamespace(name="input_tensor")]

        def run(self, _output_names, feed):
            assert "input_tensor" in feed
            return [[[6.0, 8.0, 0.0, 0.0]]]

    onnx_client = TestClient(
        create_app(
            face_engine=InsightFaceEngine(model_pack="buffalo_s"),
            uniform_engine=UniformEngine(
                onnx_model_path=str(fake_onnx_file),
                session=FakeOnnxSession(),
            ),
        )
    )
    health_onnx = onnx_client.get("/health").json()
    assert health_onnx["uniform_engine_mode"] == "onnx"
    assert health_onnx["uniform_model"] == "onnx:uniform_osnet.onnx"

    onnx_resp = onnx_client.post("/uniforms/embed", json={"image_base64": _make_png_b64()})
    assert onnx_resp.status_code == 200
    onnx_data = onnx_resp.json()
    assert onnx_data["model_name"] == "onnx:uniform_osnet.onnx"
    assert onnx_data["embedding"] == [0.6, 0.8, 0.0, 0.0]
