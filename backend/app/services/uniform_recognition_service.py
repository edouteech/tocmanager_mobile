from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import AuditLog, UniformReference
from app.schemas.surveillance_recognition import UniformReferenceOut
from app.services.storage_service import _create_s3_client, is_r2_configured, validate_and_process_image
from app.services.tenant_context_service import TenantContext
from app.services.uniform_embedder import UniformEmbedder, cosine_similarity, get_uniform_embedder
from app.services.video_storage_service import _safe_segment, delete_video_clip

VALID_UNIFORM_ANGLES = {"front", "back", "side_left", "side_right", "other"}


@dataclass(frozen=True)
class UniformMatchResult:
    detected: Optional[bool]
    confidence: Optional[float]
    matched_reference_id: Optional[str] = None
    matched_label: Optional[str] = None
    skipped_no_refs: bool = False
    model_name: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "detected": self.detected,
            "confidence": self.confidence,
            "matched_reference_id": self.matched_reference_id,
            "matched_label": self.matched_label,
            "skipped_no_refs": self.skipped_no_refs,
            "model_name": self.model_name,
        }


def _store_uniform_image(processed_bytes: bytes, mime: str, ext: str, boutique_id: str) -> tuple[str, str]:
    safe_btq = _safe_segment(boutique_id, "shared")
    filename = f"{uuid.uuid4().hex}{ext}"
    object_key = f"boutiques/{safe_btq}/uniforms/{filename}"

    if is_r2_configured():
        _create_s3_client().put_object(
            Bucket=settings.S3_BUCKET,
            Key=object_key,
            Body=processed_bytes,
            ContentType=mime,
            CacheControl="public, max-age=31536000, immutable",
        )
        public_base = (settings.S3_PUBLIC_BASE_URL or "").strip().rstrip("/")
        if public_base:
            url = f"{public_base}/{object_key}"
        elif (settings.S3_ENDPOINT_URL or "").strip():
            url = f"{settings.S3_ENDPOINT_URL.strip().rstrip('/')}/{settings.S3_BUCKET}/{object_key}"
        else:
            url = f"https://{settings.S3_BUCKET}.s3.amazonaws.com/{object_key}"
        return object_key, url

    base_dir = (Path(settings.LOCAL_UPLOAD_DIR) / "boutiques" / safe_btq / "uniforms").resolve()
    base_dir.mkdir(parents=True, exist_ok=True)
    target = (base_dir / filename).resolve()
    if base_dir not in target.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Chemin d'uniforme invalide.")
    target.write_bytes(processed_bytes)
    return object_key, f"{settings.API_V1_STR}/surveillance/uniforms/files/{safe_btq}/{filename}"


def resolve_local_uniform_path(boutique_id: str, filename: str) -> Path:
    safe_btq = _safe_segment(boutique_id, "")
    safe_name = Path(filename).name
    if not safe_btq or safe_name != filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Chemin de fichier invalide.")
    base_dir = (Path(settings.LOCAL_UPLOAD_DIR) / "boutiques" / safe_btq / "uniforms").resolve()
    candidate = (base_dir / safe_name).resolve()
    if base_dir not in candidate.parents or not candidate.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image d'uniforme introuvable.")
    return candidate


def upload_uniform_reference(
    db: Session,
    ctx: TenantContext,
    raw_bytes: bytes,
    content_type: Optional[str],
    *,
    label: str = "Uniforme",
    angle: str = "front",
    embedder: Optional[UniformEmbedder] = None,
) -> Dict[str, Any]:
    clean_label = (label or "Uniforme").strip()[:120] or "Uniforme"
    clean_angle = (angle or "front").strip().lower()
    if clean_angle not in VALID_UNIFORM_ANGLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Angle invalide (front, back, side_left, side_right, other).",
        )

    processed, mime, ext = validate_and_process_image(raw_bytes, content_type)
    active_embedder = embedder or get_uniform_embedder()
    embedding = active_embedder.extract_embedding(processed)
    storage_key, image_url = _store_uniform_image(processed, mime, ext, ctx.boutique.id)

    ref = UniformReference(
        boutique_id=ctx.boutique.id,
        label=clean_label,
        angle=clean_angle,
        image_storage_key=storage_key,
        image_url=image_url,
        embedding_json=embedding,
        model_name=active_embedder.model_name,
        created_by_user_id=ctx.user.id,
    )
    db.add(ref)
    db.flush()
    db.add(AuditLog(
        boutique_id=ctx.boutique.id,
        user_id=ctx.user.id,
        user_name=ctx.user.full_name or ctx.user.username,
        action="SURVEILLANCE_UNIFORM_UPLOAD",
        entity_type="uniform_reference",
        entity_id=ref.id,
        details={"label": clean_label, "angle": clean_angle, "model": active_embedder.model_name},
        created_at=datetime.now(timezone.utc),
    ))
    db.commit()
    db.refresh(ref)
    return UniformReferenceOut.model_validate(ref).model_dump(mode="json")


def list_uniform_references(db: Session, ctx: TenantContext) -> List[Dict[str, Any]]:
    rows = (
        db.query(UniformReference)
        .filter(UniformReference.boutique_id == ctx.boutique.id)
        .order_by(UniformReference.created_at.desc())
        .all()
    )
    return [UniformReferenceOut.model_validate(row).model_dump(mode="json") for row in rows]


def delete_uniform_reference(db: Session, ctx: TenantContext, ref_id: str) -> None:
    ref = (
        db.query(UniformReference)
        .filter(UniformReference.id == ref_id, UniformReference.boutique_id == ctx.boutique.id)
        .first()
    )
    if not ref:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Référence uniforme introuvable.")

    if ref.image_storage_key:
        try:
            delete_video_clip(ref.image_storage_key)
        except Exception:
            pass
    db.add(AuditLog(
        boutique_id=ctx.boutique.id,
        user_id=ctx.user.id,
        user_name=ctx.user.full_name or ctx.user.username,
        action="SURVEILLANCE_UNIFORM_DELETE",
        entity_type="uniform_reference",
        entity_id=ref.id,
        details={"label": ref.label, "angle": ref.angle},
        created_at=datetime.now(timezone.utc),
    ))
    db.delete(ref)
    db.commit()


def match_uniform_for_boutique(
    db: Session,
    boutique_id: str,
    frames: Sequence[bytes],
    *,
    threshold: Optional[float] = None,
    embedder: Optional[UniformEmbedder] = None,
) -> UniformMatchResult:
    refs = db.query(UniformReference).filter(UniformReference.boutique_id == boutique_id).all()
    if not refs:
        return UniformMatchResult(detected=None, confidence=None, skipped_no_refs=True)

    active_embedder = embedder or get_uniform_embedder()
    eff_threshold = float(threshold if threshold is not None else settings.SURVEILLANCE_UNIFORM_CONFIDENCE_THRESHOLD)
    best_score = 0.0
    best_ref: Optional[UniformReference] = None
    for frame in frames:
        if not frame:
            continue
        try:
            frame_vec = active_embedder.extract_embedding(frame)
        except Exception:
            continue
        for ref in refs:
            score = cosine_similarity(frame_vec, ref.embedding_json or [])
            if score > best_score or best_ref is None:
                best_score, best_ref = score, ref

    if best_ref is None:
        return UniformMatchResult(detected=False, confidence=0.0, model_name=active_embedder.model_name)

    rounded = round(max(0.0, min(1.0, best_score)), 4)
    return UniformMatchResult(
        detected=rounded >= eff_threshold,
        confidence=rounded,
        matched_reference_id=best_ref.id,
        matched_label=best_ref.label,
        model_name=active_embedder.model_name,
    )


def should_suppress_alert_for_uniform(
    zones_config: Optional[Dict[str, Any]],
    event_zones: Sequence[str],
    match: UniformMatchResult,
) -> bool:
    """Suppress alert only when uniform matches above threshold and zone rules permit."""
    if match.skipped_no_refs or match.detected is not True:
        return False
    cfg = zones_config or {}
    if not cfg.get("suppress_alert_on_uniform"):
        return False
    exempt = cfg.get("uniform_exempt_zones")
    if isinstance(exempt, list) and len(exempt) > 0:
        if not event_zones:
            return False
        allowed = {str(z).strip().lower() for z in exempt if str(z).strip()}
        return all(str(z).strip().lower() in allowed for z in event_zones)
    return True
