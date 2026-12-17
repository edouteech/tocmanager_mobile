import importlib
from io import BytesIO
from pathlib import Path
import threading
from typing import Any, List, Optional, Tuple

from PIL import Image, ImageOps

from app.image_utils import l2_normalize

HUE_BINS = 12
NEUTRAL_BINS = 4
VALUE_BINS = 4
BINS_PER_QUADRANT = HUE_BINS + NEUTRAL_BINS + VALUE_BINS
SATURATION_CHROMA_MIN = 45
TORSO_RESIZE = (96, 96)
ONNX_INPUT_SIZE = (224, 224)
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def _crop_torso(rgb_img: Image.Image) -> Image.Image:
    w, h = rgb_img.size
    return rgb_img.crop((
        int(w * 0.15),
        int(h * 0.20),
        max(int(w * 0.15) + 4, int(w * 0.85)),
        max(int(h * 0.20) + 4, int(h * 0.80)),
    ))


def _flatten_output(out: Any) -> List[float]:
    if hasattr(out, "reshape"):
        out = out.reshape(-1)
    if hasattr(out, "tolist"):
        out = out.tolist()
    while isinstance(out, list) and out and isinstance(out[0], list):
        out = [item for sub in out for item in sub]
    return [float(v) for v in out]


class UniformEngine:
    """Shared CPU uniform embedder (ONNX MobileNetV3/OSNet with Pillow HSV fallback)."""

    def __init__(
        self,
        onnx_model_path: str = "",
        session: Any = None,
        input_name: Optional[str] = None,
    ) -> None:
        self.onnx_model_path = (onnx_model_path or "").strip()
        self._session = session
        self._input_name = input_name
        self._lock = threading.Lock()

    @property
    def _has_onnx_file(self) -> bool:
        return bool(self.onnx_model_path and Path(self.onnx_model_path).is_file())

    @property
    def mode(self) -> str:
        if self._session is not None or self._has_onnx_file:
            return "onnx"
        return "pillow_hsv"

    @property
    def model_name(self) -> str:
        if self._session is not None and not self.onnx_model_path:
            return "onnx:injected"
        if self.mode == "onnx":
            return f"onnx:{Path(self.onnx_model_path).name}"
        return "pillow-torso-hsv-v1"

    def _get_onnx_session(self) -> Tuple[Any, str]:
        if self._session is not None:
            name = self._input_name or self._session.get_inputs()[0].name
            return self._session, name
        with self._lock:
            if self._session is None:
                ort = importlib.import_module("onnxruntime")
                sess = ort.InferenceSession(self.onnx_model_path, providers=["CPUExecutionProvider"])
                self._session = sess
                self._input_name = self._input_name or sess.get_inputs()[0].name
        return self._session, self._input_name

    def _build_onnx_tensor(self, torso_rgb: Image.Image) -> Any:
        resized = torso_rgb.resize(ONNX_INPUT_SIZE, Image.Resampling.BILINEAR)
        try:
            np = importlib.import_module("numpy")
        except ModuleNotFoundError:
            px = resized.load()
            w, h = resized.size
            channels = []
            for ch in range(3):
                rows = []
                for y in range(h):
                    rows.append([
                        ((px[x, y][ch] / 255.0) - IMAGENET_MEAN[ch]) / IMAGENET_STD[ch]
                        for x in range(w)
                    ])
                channels.append(rows)
            return [channels]

        arr = np.asarray(resized, dtype=np.float32) / 255.0
        mean = np.asarray(IMAGENET_MEAN, dtype=np.float32)
        std = np.asarray(IMAGENET_STD, dtype=np.float32)
        norm = (arr - mean) / std
        return np.transpose(norm, (2, 0, 1))[None, ...]

    def _extract_torso_hsv(self, torso_rgb: Image.Image) -> List[float]:
        hsv = torso_rgb.resize(TORSO_RESIZE, Image.Resampling.BILINEAR).convert("HSV")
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

    def embed_uniform(self, image_bytes: bytes) -> Tuple[List[float], str]:
        with Image.open(BytesIO(image_bytes)) as img:
            rgb = ImageOps.exif_transpose(img).convert("RGB")
            torso = _crop_torso(rgb)
            if self.mode == "onnx":
                session, input_name = self._get_onnx_session()
                tensor = self._build_onnx_tensor(torso)
                out = session.run(None, {input_name: tensor})[0]
                return l2_normalize(_flatten_output(out)), self.model_name
            return self._extract_torso_hsv(torso), self.model_name
