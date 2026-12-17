from pathlib import Path
from typing import Optional, Tuple
import uuid

from botocore.exceptions import ClientError
from fastapi import HTTPException, Response, status

from app.core.config import settings
from app.services.storage_service import _create_s3_client, is_r2_configured

ALLOWED_CLIP_MIMES = {"video/mp4", "application/octet-stream"}
_SUSPICIOUS_PREFIXES = (b"mz", b"<!doctype", b"<html", b"<script", b"<?php", b"\x7felf")


def _safe_segment(value: str, fallback: str = "item") -> str:
    cleaned = "".join(c for c in (value or "") if c.isalnum() or c in ("-", "_"))
    return cleaned or fallback


def validate_mp4_bytes(
    raw_bytes: bytes, content_type: Optional[str], max_mb: Optional[int] = None
) -> str:
    """Validate MIME type, size limit, and ISO BMFF ('ftyp') signature of an MP4 clip."""
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Fichier vidéo vide.")

    effective_max_mb = max(1, int(max_mb if max_mb is not None else settings.SURVEILLANCE_CLIP_MAX_MB))
    max_bytes = effective_max_mb * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Clip vidéo trop volumineux (maximum {effective_max_mb} Mo).",
        )

    norm_mime = (content_type or "").split(";")[0].strip().lower()
    if norm_mime and norm_mime not in ALLOWED_CLIP_MIMES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Format MIME non autorisé (video/mp4 requis).",
        )

    head = raw_bytes.lstrip()[:32].lower()
    if any(head.startswith(sig) for sig in _SUSPICIOUS_PREFIXES):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Contenu potentiellement dangereux rejeté.",
        )

    if len(raw_bytes) < 12 or raw_bytes[4:8] != b"ftyp":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Le fichier transmis n'est pas un conteneur MP4 valide.",
        )
    return "video/mp4"


def store_video_clip(
    raw_bytes: bytes, content_type: Optional[str], boutique_id: str, event_id: str
) -> str:
    """Validate and persist an MP4 clip to R2/S3 or local upload storage."""
    mime = validate_mp4_bytes(raw_bytes, content_type)
    safe_btq = _safe_segment(boutique_id, "shared")
    safe_evt = _safe_segment(event_id, "evt")
    filename = f"{safe_evt}_{uuid.uuid4().hex[:12]}.mp4"
    object_key = f"boutiques/{safe_btq}/clips/{filename}"

    if is_r2_configured():
        client = _create_s3_client()
        client.put_object(
            Bucket=settings.S3_BUCKET,
            Key=object_key,
            Body=raw_bytes,
            ContentType=mime,
            CacheControl="private, max-age=300",
        )
        return object_key

    base_dir = (Path(settings.LOCAL_UPLOAD_DIR) / "boutiques" / safe_btq / "clips").resolve()
    base_dir.mkdir(parents=True, exist_ok=True)
    target = (base_dir / filename).resolve()
    if base_dir not in target.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Chemin de clip invalide.")
    target.write_bytes(raw_bytes)
    return object_key


def _resolve_local_clip_path(storage_key: str) -> Path:
    root = Path(settings.LOCAL_UPLOAD_DIR).resolve()
    candidate = (root / storage_key).resolve()
    if root not in candidate.parents or not candidate.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip vidéo introuvable.")
    return candidate


def read_clip_bytes(storage_key: str) -> bytes:
    """Read full MP4 bytes from R2/S3 or local storage."""
    if not storage_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip vidéo manquant.")
    if is_r2_configured():
        client = _create_s3_client()
        resp = client.get_object(Bucket=settings.S3_BUCKET, Key=storage_key)
        return resp["Body"].read()
    return _resolve_local_clip_path(storage_key).read_bytes()


def _parse_byte_range(range_header: str, total_size: int) -> Tuple[int, int]:
    if not range_header.startswith("bytes="):
        raise HTTPException(status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE, detail="En-tête Range invalide.")
    spec = range_header[len("bytes="):].split(",", 1)[0].strip()
    if "-" not in spec:
        raise HTTPException(status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE, detail="Plage d'octets invalide.")
    start_str, end_str = spec.split("-", 1)
    try:
        if start_str == "":
            suffix_len = int(end_str)
            if suffix_len <= 0:
                raise ValueError
            start = max(0, total_size - suffix_len)
            end = total_size - 1
        else:
            start = int(start_str)
            end = int(end_str) if end_str else total_size - 1
    except ValueError:
        raise HTTPException(status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE, detail="Plage d'octets invalide.")

    if start < 0 or end < start or start >= total_size:
        raise HTTPException(
            status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
            detail="Plage d'octets hors limites.",
            headers={"Content-Range": f"bytes */{total_size}"},
        )
    return start, min(end, total_size - 1)


def build_clip_range_response(storage_key: str, range_header: Optional[str]) -> Response:
    """Stream an MP4 clip with HTTP 206 Partial Content support for video seeking."""
    if not storage_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip vidéo indisponible.")

    if is_r2_configured():
        client = _create_s3_client()
        head = client.head_object(Bucket=settings.S3_BUCKET, Key=storage_key)
        total_size = int(head["ContentLength"])
        if range_header:
            start, end = _parse_byte_range(range_header, total_size)
            obj = client.get_object(
                Bucket=settings.S3_BUCKET, Key=storage_key, Range=f"bytes={start}-{end}"
            )
            chunk = obj["Body"].read()
            return Response(
                content=chunk,
                status_code=status.HTTP_206_PARTIAL_CONTENT,
                media_type="video/mp4",
                headers={
                    "Accept-Ranges": "bytes",
                    "Content-Range": f"bytes {start}-{end}/{total_size}",
                    "Content-Length": str(len(chunk)),
                    "Cache-Control": "private, max-age=300",
                },
            )
        obj = client.get_object(Bucket=settings.S3_BUCKET, Key=storage_key)
        body = obj["Body"].read()
        return Response(
            content=body,
            status_code=status.HTTP_200_OK,
            media_type="video/mp4",
            headers={"Accept-Ranges": "bytes", "Content-Length": str(len(body))},
        )

    path = _resolve_local_clip_path(storage_key)
    total_size = path.stat().st_size
    if not range_header:
        data = path.read_bytes()
        return Response(
            content=data,
            status_code=status.HTTP_200_OK,
            media_type="video/mp4",
            headers={"Accept-Ranges": "bytes", "Content-Length": str(total_size)},
        )

    start, end = _parse_byte_range(range_header, total_size)
    length = end - start + 1
    with path.open("rb") as fh:
        fh.seek(start)
        chunk = fh.read(length)
    return Response(
        content=chunk,
        status_code=status.HTTP_206_PARTIAL_CONTENT,
        media_type="video/mp4",
        headers={
            "Accept-Ranges": "bytes",
            "Content-Range": f"bytes {start}-{end}/{total_size}",
            "Content-Length": str(len(chunk)),
            "Cache-Control": "private, max-age=300",
        },
    )


def delete_video_clip(storage_key: str) -> bool:
    """Delete an MP4 clip from R2/S3 or local upload storage idempotently."""
    if not storage_key:
        return False

    if is_r2_configured():
        client = _create_s3_client()
        try:
            client.delete_object(Bucket=settings.S3_BUCKET, Key=storage_key)
            return True
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code") or "")
            if code in ("NoSuchKey", "404", "NotFound"):
                return False
            raise

    root = Path(settings.LOCAL_UPLOAD_DIR).resolve()
    candidate = (root / storage_key).resolve()
    if root not in candidate.parents:
        raise ValueError("Chemin de clip invalide.")
    if not candidate.is_file():
        return False
    candidate.unlink()
    return True
