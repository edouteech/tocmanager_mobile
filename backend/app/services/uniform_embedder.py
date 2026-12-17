import importlib
from io import BytesIO
import math
from pathlib import Path
from typing import List, Optional, Protocol, Sequence

from PIL import Image, ImageOps

from app.core.config import settings

HUE_BINS = 12
NEUTRAL_BINS = 4
VALUE_BINS = 4
BINS_PER_QUADRANT = HUE_BINS + NEUTRAL_BINS + VALUE_BINS  # 20 dims * 4 quadrants = 80 dims
SATURATION_CHROMA_MIN = 45
TORSO_RESIZE = (96, 96)


class UniformEmbedder(Protocol):
    """Shared CPU embedding extractor for uniform similarity across boutiques."""

    model_name: str

    def extract_embedding(self, image_bytes: bytes) -> List[float]:
        ...


def l2_normalize(vec: Sequence[float]) -> List[float]:
    norm = math.sqrt(sum(float(v) * float(v) for v in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    return [round(float(v) / norm, 6) for v in vec]


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(float(a) * float(b) for a, b in zip(vec_a, vec_b))
    na = math.sqrt(sum(float(a) * float(a) for a in vec_a))
    nb = math.sqrt(sum(float(b) * float(b) for b in vec_b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return max(-1.0, min(1.0, dot / (na * nb)))


class PillowTorsoUniformEmbedder:
    """Zero-retrain CPU uniform embedder using 2x2 torso HSV spatial histograms."""

    model_name = "pillow-torso-hsv-v1"

    def extract_embedding(self, image_bytes: bytes) -> List[float]:
        with Image.open(BytesIO(image_bytes)) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            w, h = img.size
            crop = img.crop((
                int(w * 0.15),
                int(h * 0.20),
                max(int(w * 0.15) + 4, int(w * 0.85)),
                max(int(h * 0.20) + 4, int(h * 0.80)),
            ))
            hsv = crop.resize(TORSO_RESIZE, Image.Resampling.BILINEAR).convert("HSV")
            px = hsv.load()
            rw, rh = hsv.size
            mid_x, mid_y = rw // 2, rh // 2

            features: List[float] = []
            for qy in (0, 1):
                y0, y1 = (0, mid_y) if qy == 0 else (mid_y, rh)
                for qx in (0, 1):
                    x0, x1 = (0, mid_x) if qx == 0 else (mid_x, rw)
                    hist = [0.0] * BINS_PER_QUADRANT
                    for y in range(y0, y1):
                        for x in range(x0, x1):
                            hue, sat, val = px[x, y]
                            if sat >= SATURATION_CHROMA_MIN:
                                h_bin = min(HUE_BINS - 1, (hue * HUE_BINS) // 256)
                                hist[h_bin] += 1.0
                            else:
                                n_bin = min(NEUTRAL_BINS - 1, (val * NEUTRAL_BINS) // 256)
                                hist[HUE_BINS + n_bin] += 1.0
                            v_bin = min(VALUE_BINS - 1, (val * VALUE_BINS) // 256)
                            hist[HUE_BINS + NEUTRAL_BINS + v_bin] += 0.5
                    features.extend(hist)
        return l2_normalize(features)


class OnnxUniformEmbedder:
    """Optional shared ONNX CPU embedding extractor (no per-store retraining)."""

    def __init__(self, model_path: str) -> None:
        if not model_path or not Path(model_path).is_file():
            raise ValueError(f"Modèle ONNX uniforme introuvable : {model_path}")
        ort = importlib.import_module("onnxruntime")
        self._np = importlib.import_module("numpy")
        self._session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
        self._input_name = self._session.get_inputs()[0].name
        self.model_name = f"onnx:{Path(model_path).name}"

    def extract_embedding(self, image_bytes: bytes) -> List[float]:
        np = self._np
        with Image.open(BytesIO(image_bytes)) as img:
            rgb = ImageOps.exif_transpose(img).convert("RGB").resize((224, 224), Image.Resampling.BILINEAR)
            arr = np.asarray(rgb, dtype=np.float32) / 255.0
        chw = np.transpose(arr, (2, 0, 1))[None, ...]
        out = self._session.run(None, {self._input_name: chw})[0]
        return l2_normalize(out.reshape(-1).tolist())


_CACHED_KEY: Optional[str] = None
_CACHED_EMBEDDER: Optional[UniformEmbedder] = None


def get_uniform_embedder() -> UniformEmbedder:
    global _CACHED_KEY, _CACHED_EMBEDDER
    provider = (settings.SURVEILLANCE_UNIFORM_MODEL_PROVIDER or "pillow_hsv").strip().lower()
    onnx_path = (settings.SURVEILLANCE_UNIFORM_ONNX_MODEL_PATH or "").strip()
    cache_key = f"{provider}:{onnx_path}"
    if _CACHED_EMBEDDER is not None and _CACHED_KEY == cache_key:
        return _CACHED_EMBEDDER

    if provider == "onnx" and onnx_path:
        embedder: UniformEmbedder = OnnxUniformEmbedder(onnx_path)
    else:
        embedder = PillowTorsoUniformEmbedder()
    _CACHED_KEY = cache_key
    _CACHED_EMBEDDER = embedder
    return embedder
