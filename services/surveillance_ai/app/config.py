from dataclasses import dataclass
import os

DEFAULT_MAX_IMAGE_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class AiServiceConfig:
    """Configuration for the local CPU surveillance AI microservice."""

    face_model_pack: str = "buffalo_s"
    face_det_size: int = 640
    insightface_home: str = "/models/insightface"
    uniform_onnx_model_path: str = ""
    max_image_bytes: int = DEFAULT_MAX_IMAGE_BYTES


def load_config() -> AiServiceConfig:
    return AiServiceConfig(
        face_model_pack=os.getenv("FACE_MODEL_PACK", "buffalo_s").strip() or "buffalo_s",
        face_det_size=max(160, int(os.getenv("FACE_DET_SIZE", "640"))),
        insightface_home=os.getenv("INSIGHTFACE_HOME", "/models/insightface").strip() or "/models/insightface",
        uniform_onnx_model_path=os.getenv("UNIFORM_ONNX_MODEL_PATH", "").strip(),
        max_image_bytes=max(1024, int(os.getenv("MAX_IMAGE_BYTES", str(DEFAULT_MAX_IMAGE_BYTES)))),
    )
