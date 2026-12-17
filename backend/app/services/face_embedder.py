import base64
from collections import deque
from dataclasses import dataclass
import importlib
from io import BytesIO
from pathlib import Path
from typing import List, Optional, Protocol, Tuple

import httpx
from PIL import Image, ImageFilter, ImageOps, ImageStat

from app.core.config import settings
from app.services.uniform_embedder import l2_normalize

MIN_FACE_IMAGE_DIM = 64
MIN_SHARPNESS_STDDEV = 8.0
GRID_SIZE = 32
CROP_EMBED_SIZE = 32


@dataclass(frozen=True)
class DetectedFace:
    bbox: Tuple[int, int, int, int]
    embedding: List[float]
    quality_score: float


class FaceRecognitionBackend(Protocol):
    """Abstract local CPU face detection & embedding backend."""

    model_name: str

    def detect_and_embed_faces(self, image_bytes: bytes) -> List[DetectedFace]:
        ...


def _edge_stddev(gray_img: Image.Image) -> float:
    edges = gray_img.filter(ImageFilter.FIND_EDGES)
    if edges.width > 4 and edges.height > 4:
        edges = edges.crop((2, 2, edges.width - 2, edges.height - 2))
    return float(ImageStat.Stat(edges).stddev[0])


def _compute_face_embedding(crop_rgb: Image.Image) -> List[float]:
    small = crop_rgb.resize((CROP_EMBED_SIZE, CROP_EMBED_SIZE), Image.Resampling.BILINEAR)
    edge_img = small.convert("L").filter(ImageFilter.FIND_EDGES)
    rgb_px = small.load()
    edge_px = edge_img.load()
    step = CROP_EMBED_SIZE // 4
    feats: List[float] = []
    for gy in range(4):
        for gx in range(4):
            sr = sg = sb = se = 0.0
            cnt = step * step
            for y in range(gy * step, (gy + 1) * step):
                for x in range(gx * step, (gx + 1) * step):
                    r, g, b = rgb_px[x, y]
                    sr += r
                    sg += g
                    sb += b
                    is_border = x == 0 or y == 0 or x == CROP_EMBED_SIZE - 1 or y == CROP_EMBED_SIZE - 1
                    se += 0.0 if is_border else edge_px[x, y]
            feats.extend([
                (sr / (cnt * 255.0)) - 0.5,
                (sg / (cnt * 255.0)) - 0.5,
                (sb / (cnt * 255.0)) - 0.5,
                (se / (cnt * 255.0)) - 0.15,
            ])
    return l2_normalize(feats)


def _find_salient_boxes(rgb_img: Image.Image) -> List[Tuple[int, int, int, int]]:
    w, h = rgb_img.size
    small = rgb_img.resize((GRID_SIZE, GRID_SIZE), Image.Resampling.BILINEAR)
    edges = small.convert("L").filter(ImageFilter.FIND_EDGES)
    px = small.load()
    epx = edges.load()
    corners = [px[0, 0], px[GRID_SIZE - 1, 0], px[0, GRID_SIZE - 1], px[GRID_SIZE - 1, GRID_SIZE - 1]]
    bg = tuple(sorted(c[i] for c in corners)[1] for i in range(3))

    active = [[False] * GRID_SIZE for _ in range(GRID_SIZE)]
    for y in range(GRID_SIZE):
        for x in range(GRID_SIZE):
            r, g, b = px[x, y]
            dist = abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2])
            interior = 1 <= x < GRID_SIZE - 1 and 1 <= y < GRID_SIZE - 1
            if dist > 30 or (interior and epx[x, y] > 24):
                active[y][x] = True

    visited = [[False] * GRID_SIZE for _ in range(GRID_SIZE)]
    boxes: List[Tuple[int, int, int, int]] = []
    for y in range(GRID_SIZE):
        for x in range(GRID_SIZE):
            if not active[y][x] or visited[y][x]:
                continue
            q = deque([(x, y)])
            visited[y][x] = True
            min_x = max_x = x
            min_y = max_y = y
            area = 0
            while q:
                cx, cy = q.popleft()
                area += 1
                min_x, max_x = min(min_x, cx), max(max_x, cx)
                min_y, max_y = min(min_y, cy), max(max_y, cy)
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        nx, ny = cx + dx, cy + dy
                        if 0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE and active[ny][nx] and not visited[ny][nx]:
                            visited[ny][nx] = True
                            q.append((nx, ny))
            gw, gh = max_x - min_x + 1, max_y - min_y + 1
            if area >= 12 and gw >= 3 and gh >= 3 and area < int(GRID_SIZE * GRID_SIZE * 0.78):
                x0 = max(0, int(min_x * w / GRID_SIZE))
                y0 = max(0, int(min_y * h / GRID_SIZE))
                x1 = min(w, int((max_x + 1) * w / GRID_SIZE))
                y1 = min(h, int((max_y + 1) * h / GRID_SIZE))
                boxes.append((x0, y0, x1, y1))
    boxes.sort(key=lambda b: (b[0], b[1]))
    return boxes[:8]


class PillowLocalFaceBackend:
    """Zero-dependency CPU face validator, multi-region locator and descriptor extractor."""

    model_name = "pillow-face-local-v1"

    def detect_and_embed_faces(self, image_bytes: bytes) -> List[DetectedFace]:
        with Image.open(BytesIO(image_bytes)) as img:
            rgb = ImageOps.exif_transpose(img).convert("RGB")
            w, h = rgb.size
            if w < MIN_FACE_IMAGE_DIM or h < MIN_FACE_IMAGE_DIM:
                return []
            global_sharpness = _edge_stddev(rgb.convert("L"))
            if global_sharpness < MIN_SHARPNESS_STDDEV:
                return []

            boxes = _find_salient_boxes(rgb)
            if not boxes:
                boxes = [(int(w * 0.15), int(h * 0.10), int(w * 0.85), int(h * 0.85))]

            faces: List[DetectedFace] = []
            for box in boxes:
                crop = rgb.crop(box)
                if crop.width < 16 or crop.height < 16:
                    continue
                sharp = _edge_stddev(crop.convert("L"))
                if sharp < MIN_SHARPNESS_STDDEV:
                    continue
                quality = round(min(1.0, sharp / 32.0), 3)
                faces.append(DetectedFace(bbox=box, embedding=_compute_face_embedding(crop), quality_score=quality))
            return faces


class OnnxFaceBackend:
    """Optional InsightFace/YuNet ONNX CPU backend when model weights are configured."""

    def __init__(self, detector_path: str, embedder_path: str) -> None:
        if not detector_path or not Path(embedder_path).is_file():
            raise ValueError("Modèles ONNX faciaux introuvables.")
        ort = importlib.import_module("onnxruntime")
        self._np = importlib.import_module("numpy")
        self._det = ort.InferenceSession(detector_path, providers=["CPUExecutionProvider"]) if Path(detector_path).is_file() else None
        self._emb = ort.InferenceSession(embedder_path, providers=["CPUExecutionProvider"])
        self._emb_in = self._emb.get_inputs()[0].name
        self.model_name = f"onnx-face:{Path(embedder_path).name}"

    def detect_and_embed_faces(self, image_bytes: bytes) -> List[DetectedFace]:
        np = self._np
        with Image.open(BytesIO(image_bytes)) as img:
            rgb = ImageOps.exif_transpose(img).convert("RGB")
            if rgb.width < MIN_FACE_IMAGE_DIM or rgb.height < MIN_FACE_IMAGE_DIM:
                return []
            resized = rgb.resize((112, 112), Image.Resampling.BILINEAR)
            arr = (np.asarray(resized, dtype=np.float32) - 127.5) / 128.0
        chw = np.transpose(arr, (2, 0, 1))[None, ...]
        vec = self._emb.run(None, {self._emb_in: chw})[0].reshape(-1).tolist()
        return [DetectedFace(bbox=(0, 0, rgb.width, rgb.height), embedding=l2_normalize(vec), quality_score=1.0)]


class HttpFaceBackend:
    """Optional local HTTP microservice backend (e.g. InsightFace container on CPU)."""

    model_name = "http-local-face"

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def detect_and_embed_faces(self, image_bytes: bytes) -> List[DetectedFace]:
        resp = httpx.post(
            f"{self.base_url}/faces/embed",
            json={"image_base64": base64.b64encode(image_bytes).decode("ascii")},
            timeout=15.0,
        )
        resp.raise_for_status()
        out: List[DetectedFace] = []
        for item in resp.json().get("faces") or []:
            bbox = tuple(int(v) for v in (item.get("bbox") or [0, 0, 0, 0])[:4])
            out.append(DetectedFace(bbox=bbox, embedding=l2_normalize(item.get("embedding") or []), quality_score=float(item.get("quality_score") or 1.0)))
        return out


_CACHED_FACE_KEY: Optional[str] = None
_CACHED_FACE_BACKEND: Optional[FaceRecognitionBackend] = None


def get_face_backend() -> FaceRecognitionBackend:
    global _CACHED_FACE_KEY, _CACHED_FACE_BACKEND
    provider = (settings.SURVEILLANCE_FACE_PROVIDER or "pillow_local").strip().lower()
    emb_path = (settings.SURVEILLANCE_FACE_ONNX_EMBEDDER_PATH or "").strip()
    det_path = (settings.SURVEILLANCE_FACE_ONNX_DETECTOR_PATH or "").strip()
    http_url = (settings.SURVEILLANCE_FACE_HTTP_URL or "").strip()
    key = f"{provider}:{det_path}:{emb_path}:{http_url}"
    if _CACHED_FACE_BACKEND is not None and _CACHED_FACE_KEY == key:
        return _CACHED_FACE_BACKEND

    if provider == "onnx" and emb_path:
        backend: FaceRecognitionBackend = OnnxFaceBackend(det_path, emb_path)
    elif provider == "http" and http_url:
        backend = HttpFaceBackend(http_url)
    else:
        backend = PillowLocalFaceBackend()
    _CACHED_FACE_KEY = key
    _CACHED_FACE_BACKEND = backend
    return backend
