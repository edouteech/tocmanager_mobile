import importlib
from io import BytesIO
import threading
from typing import Any, Dict, List

from PIL import Image, ImageOps

from app.image_utils import l2_normalize


def _extract_attr(item: Any, key: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _to_float_list(raw: Any) -> List[float]:
    if raw is None:
        return []
    if hasattr(raw, "reshape"):
        raw = raw.reshape(-1)
    if hasattr(raw, "tolist"):
        raw = raw.tolist()
    return [float(v) for v in raw]


class InsightFaceEngine:
    """Lazy-loaded InsightFace CPU engine (SCRFD detection + ArcFace embeddings)."""

    def __init__(
        self,
        model_pack: str = "buffalo_s",
        det_size: int = 640,
        models_dir: str = "/models/insightface",
        analyzer: Any = None,
    ) -> None:
        self.model_pack = (model_pack or "buffalo_s").strip()
        self.det_size = max(160, int(det_size))
        self.models_dir = models_dir or "/models/insightface"
        self._analyzer = analyzer
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return f"insightface:{self.model_pack}"

    @property
    def is_loaded(self) -> bool:
        return self._analyzer is not None

    def _get_analyzer(self) -> Any:
        if self._analyzer is not None:
            return self._analyzer
        with self._lock:
            if self._analyzer is None:
                mod = importlib.import_module("insightface.app")
                analyzer = mod.FaceAnalysis(
                    name=self.model_pack,
                    root=self.models_dir,
                    allowed_modules=["detection", "recognition"],
                    providers=["CPUExecutionProvider"],
                )
                analyzer.prepare(ctx_id=-1, det_size=(self.det_size, self.det_size))
                self._analyzer = analyzer
        return self._analyzer

    def _prepare_frame(self, image_bytes: bytes) -> Any:
        with Image.open(BytesIO(image_bytes)) as img:
            rgb = ImageOps.exif_transpose(img).convert("RGB")
        try:
            np = importlib.import_module("numpy")
        except ModuleNotFoundError:
            return rgb
        return np.asarray(rgb, dtype=np.uint8)[:, :, ::-1]

    def embed_faces(self, image_bytes: bytes) -> List[Dict[str, Any]]:
        frame = self._prepare_frame(image_bytes)
        analyzer = self._get_analyzer()
        detected = analyzer.get(frame) or []

        results: List[Dict[str, Any]] = []
        for item in detected:
            raw_emb = _extract_attr(item, "normed_embedding")
            if raw_emb is None:
                raw_emb = _extract_attr(item, "embedding")
            vec = l2_normalize(_to_float_list(raw_emb))
            if not vec or all(abs(v) <= 1e-12 for v in vec):
                continue

            raw_bbox = _to_float_list(_extract_attr(item, "bbox"))
            if len(raw_bbox) < 4:
                raw_bbox = [0.0, 0.0, 0.0, 0.0]
            bbox = [int(round(v)) for v in raw_bbox[:4]]

            raw_score = _extract_attr(item, "det_score")
            if raw_score is None:
                raw_score = _extract_attr(item, "quality_score", 1.0)
            quality = round(max(0.0, min(1.0, float(raw_score))), 4)

            results.append({
                "bbox": bbox,
                "embedding": vec,
                "quality_score": quality,
            })
        return results
