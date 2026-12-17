import base64
import binascii
from io import BytesIO
import math
from typing import List, Sequence

from PIL import Image, UnidentifiedImageError


class InvalidImageError(ValueError):
    """Raised when an input image payload cannot be decoded safely."""


def l2_normalize(vec: Sequence[float]) -> List[float]:
    norm = math.sqrt(sum(float(v) * float(v) for v in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    return [round(float(v) / norm, 6) for v in vec]


def decode_base64_image(image_base64: str, max_bytes: int = 10 * 1024 * 1024) -> bytes:
    cleaned = (image_base64 or "").strip()
    if not cleaned:
        raise InvalidImageError("Empty image payload.")
    if "," in cleaned and cleaned.lower().startswith("data:image/"):
        cleaned = cleaned.split(",", 1)[1].strip()
    try:
        raw = base64.b64decode(cleaned, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise InvalidImageError("Invalid base64 image payload.") from exc
    if not raw:
        raise InvalidImageError("Decoded image payload is empty.")
    if len(raw) > max_bytes:
        raise InvalidImageError("Image payload exceeds size limit.")
    try:
        with Image.open(BytesIO(raw)) as img:
            img.load()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidImageError("Corrupt or unsupported image bytes.") from exc
    return raw
