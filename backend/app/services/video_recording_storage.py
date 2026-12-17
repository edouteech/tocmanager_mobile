from pathlib import Path
from typing import Optional

from fastapi import HTTPException, Response, status

from app.core.config import settings
from app.services.storage_service import _create_s3_client, is_r2_configured
from app.services.video_storage_service import (
    _safe_segment,
    build_clip_range_response,
    validate_mp4_bytes,
)


def store_recording_bytes(
    raw_bytes: bytes,
    content_type: Optional[str],
    boutique_id: str,
    camera_id: str,
    recording_id: str,
) -> str:
    """Validate and persist (or progressively overwrite) a continuous MP4 recording segment."""
    mime = validate_mp4_bytes(
        raw_bytes, content_type, max_mb=settings.SURVEILLANCE_RECORDING_MAX_MB
    )
    safe_btq = _safe_segment(boutique_id, "shared")
    safe_cam = _safe_segment(camera_id, "cam")
    safe_rec = _safe_segment(recording_id, "rec")
    filename = f"{safe_rec}.mp4"
    object_key = f"boutiques/{safe_btq}/recordings/{safe_cam}/{filename}"

    if is_r2_configured():
        client = _create_s3_client()
        client.put_object(
            Bucket=settings.S3_BUCKET,
            Key=object_key,
            Body=raw_bytes,
            ContentType=mime,
            CacheControl="no-store",
        )
        return object_key

    base_dir = (
        Path(settings.LOCAL_UPLOAD_DIR) / "boutiques" / safe_btq / "recordings" / safe_cam
    ).resolve()
    base_dir.mkdir(parents=True, exist_ok=True)
    target = (base_dir / filename).resolve()
    if base_dir not in target.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Chemin d'enregistrement invalide."
        )
    tmp_target = base_dir / f".{filename}.tmp"
    tmp_target.write_bytes(raw_bytes)
    tmp_target.replace(target)
    return object_key


def build_recording_range_response(
    storage_key: str,
    range_header: Optional[str],
    in_progress: bool = False,
) -> Response:
    """Stream a continuous recording MP4 with HTTP 206 support and no-store when growing."""
    resp = build_clip_range_response(storage_key, range_header)
    if in_progress:
        resp.headers["Cache-Control"] = "no-store"
    return resp
