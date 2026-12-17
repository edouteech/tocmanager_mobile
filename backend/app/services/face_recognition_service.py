from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import AuditLog, BoutiqueUserMembership, EmployeeFaceReference, StoreSetting, User
from app.schemas.surveillance_recognition import EmployeeFaceRefOut
from app.services.face_embedder import FaceRecognitionBackend, get_face_backend
from app.services.storage_service import validate_and_process_image
from app.services.tenant_context_service import TenantContext
from app.services.uniform_embedder import cosine_similarity

FACE_SETTING_KEY = "surveillance_face_recognition_enabled"


@dataclass(frozen=True)
class RecognizedEmployee:
    user_id: str
    name: str
    confidence: float


@dataclass(frozen=True)
class FaceMatchSummary:
    enabled: bool
    total_faces_detected: int = 0
    recognized_employees: tuple[RecognizedEmployee, ...] = ()
    unknown_faces_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "total_faces_detected": self.total_faces_detected,
            "recognized_employees": [
                {"user_id": e.user_id, "name": e.name, "confidence": e.confidence}
                for e in self.recognized_employees
            ],
            "unknown_faces_count": self.unknown_faces_count,
        }


def is_face_recognition_enabled(db: Session, boutique_id: str) -> bool:
    row = db.query(StoreSetting.value).filter(
        StoreSetting.boutique_id == boutique_id, StoreSetting.key == FACE_SETTING_KEY
    ).first()
    return bool(row and row[0] is not None and str(row[0]).strip().lower() in ("1", "true", "yes", "on"))


def get_face_config(db: Session, boutique_id: str) -> Dict[str, Any]:
    return {
        "enabled": is_face_recognition_enabled(db, boutique_id),
        "provider": settings.SURVEILLANCE_FACE_PROVIDER,
        "threshold": float(settings.SURVEILLANCE_FACE_MATCH_THRESHOLD),
    }


def set_face_recognition_enabled(db: Session, ctx: TenantContext, enabled: bool) -> Dict[str, Any]:
    row = db.query(StoreSetting).filter(
        StoreSetting.boutique_id == ctx.boutique.id, StoreSetting.key == FACE_SETTING_KEY
    ).first()
    val = "true" if enabled else "false"
    if row:
        row.value = val
    else:
        db.add(StoreSetting(boutique_id=ctx.boutique.id, key=FACE_SETTING_KEY, value=val))
    db.add(AuditLog(
        boutique_id=ctx.boutique.id, user_id=ctx.user.id, user_name=ctx.user.full_name or ctx.user.username,
        action="SURVEILLANCE_FACE_CONFIG_UPDATE", entity_type="store_setting", entity_id=ctx.boutique.id,
        details={"enabled": enabled}, created_at=datetime.now(timezone.utc),
    ))
    db.commit()
    return get_face_config(db, ctx.boutique.id)


def _serialize_face_ref(db: Session, ref: EmployeeFaceReference) -> Dict[str, Any]:
    user = db.query(User.full_name, User.username).filter(User.id == ref.user_id).first()
    data = EmployeeFaceRefOut.model_validate(ref).model_dump(mode="json")
    data["employee_name"] = (user[0] or user[1]) if user else None
    return data


def enroll_employee_face(
    db: Session, ctx: TenantContext, user_id: str, raw_bytes: bytes, content_type: Optional[str],
    *, consent_confirmed: bool = False, backend: Optional[FaceRecognitionBackend] = None,
) -> Dict[str, Any]:
    if not consent_confirmed:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Le consentement employé est requis avant l'enregistrement biométrique.")
    member = (
        db.query(User, BoutiqueUserMembership)
        .join(BoutiqueUserMembership, BoutiqueUserMembership.user_id == User.id)
        .filter(BoutiqueUserMembership.boutique_id == ctx.boutique.id, BoutiqueUserMembership.user_id == user_id, User.role != "superadmin")
        .first()
    )
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employé introuvable dans cette boutique.")
    target_user, _ = member

    processed, _, _ = validate_and_process_image(raw_bytes, content_type)
    active_backend = backend or get_face_backend()
    faces = active_backend.detect_and_embed_faces(processed)
    if not faces:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Aucun visage clair détecté sur la photo (image floue, sombre ou sans visage).")
    if len(faces) > 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Plusieurs visages détectés : fournissez une photo avec un seul employé.")

    face = faces[0]
    ref = EmployeeFaceReference(
        boutique_id=ctx.boutique.id, user_id=target_user.id, embedding_json=face.embedding,
        model_name=active_backend.model_name, quality_score=face.quality_score,
        consent_recorded_at=datetime.now(timezone.utc), consent_recorded_by_user_id=ctx.user.id,
    )
    db.add(ref)
    db.flush()
    db.add(AuditLog(
        boutique_id=ctx.boutique.id, user_id=ctx.user.id, user_name=ctx.user.full_name or ctx.user.username,
        action="SURVEILLANCE_FACE_ENROLL", entity_type="employee_face_reference", entity_id=ref.id,
        details={"target_user_id": target_user.id, "model": active_backend.model_name}, created_at=datetime.now(timezone.utc),
    ))
    db.commit()
    db.refresh(ref)
    return _serialize_face_ref(db, ref)


def list_employee_face_references(db: Session, ctx: TenantContext, user_id: Optional[str] = None) -> List[Dict[str, Any]]:
    query = db.query(EmployeeFaceReference).filter(EmployeeFaceReference.boutique_id == ctx.boutique.id)
    if user_id:
        query = query.filter(EmployeeFaceReference.user_id == user_id)
    return [_serialize_face_ref(db, row) for row in query.order_by(EmployeeFaceReference.created_at.desc()).all()]


def delete_employee_face_reference(db: Session, ctx: TenantContext, ref_id: str) -> None:
    ref = db.query(EmployeeFaceReference).filter(
        EmployeeFaceReference.id == ref_id, EmployeeFaceReference.boutique_id == ctx.boutique.id
    ).first()
    if not ref:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Empreinte faciale introuvable.")
    db.add(AuditLog(
        boutique_id=ctx.boutique.id, user_id=ctx.user.id, user_name=ctx.user.full_name or ctx.user.username,
        action="SURVEILLANCE_FACE_DELETE", entity_type="employee_face_reference", entity_id=ref.id,
        details={"target_user_id": ref.user_id}, created_at=datetime.now(timezone.utc),
    ))
    db.delete(ref)
    db.commit()


def purge_employee_faces_for_user(db: Session, boutique_id: str, user_id: str) -> int:
    deleted = db.query(EmployeeFaceReference).filter(
        EmployeeFaceReference.boutique_id == boutique_id, EmployeeFaceReference.user_id == user_id
    ).delete(synchronize_session=False)
    return int(deleted or 0)


def identify_employees_in_frames(
    db: Session, boutique_id: str, frames: Sequence[bytes],
    *, threshold: Optional[float] = None, backend: Optional[FaceRecognitionBackend] = None,
) -> FaceMatchSummary:
    if not is_face_recognition_enabled(db, boutique_id):
        return FaceMatchSummary(enabled=False)
    rows = (
        db.query(EmployeeFaceReference, User.full_name, User.username)
        .join(User, User.id == EmployeeFaceReference.user_id)
        .filter(EmployeeFaceReference.boutique_id == boutique_id, User.is_active == True)
        .all()
    )
    if not rows:
        return FaceMatchSummary(enabled=True)

    active_backend = backend or get_face_backend()
    eff_threshold = float(threshold if threshold is not None else settings.SURVEILLANCE_FACE_MATCH_THRESHOLD)
    recognized_map: Dict[str, RecognizedEmployee] = {}
    total_faces = 0
    unknown_faces = 0

    for frame in frames:
        if not frame:
            continue
        try:
            detected_faces = active_backend.detect_and_embed_faces(frame)
        except Exception:
            continue
        for face in detected_faces:
            total_faces += 1
            best_score, best_match = 0.0, None
            for ref, full_name, username in rows:
                score = cosine_similarity(face.embedding, ref.embedding_json or [])
                if score > best_score:
                    best_score, best_match = score, (ref.user_id, full_name or username)
            if best_match and best_score >= eff_threshold:
                uid, uname = best_match
                conf = round(min(1.0, best_score), 4)
                prev = recognized_map.get(uid)
                if not prev or conf > prev.confidence:
                    recognized_map[uid] = RecognizedEmployee(user_id=uid, name=uname, confidence=conf)
            else:
                unknown_faces += 1

    return FaceMatchSummary(
        enabled=True, total_faces_detected=total_faces,
        recognized_employees=tuple(recognized_map.values()), unknown_faces_count=unknown_faces,
    )


def should_suppress_alert_for_faces(
    zones_config: Optional[Dict[str, Any]], event_zones: Sequence[str], summary: FaceMatchSummary,
) -> bool:
    """Suppress alert only if enabled, known employee present, NO unknown faces, and zone permits."""
    if not summary.enabled or summary.total_faces_detected <= 0 or not summary.recognized_employees:
        return False
    if summary.unknown_faces_count > 0:
        return False
    cfg = zones_config or {}
    if not cfg.get("suppress_alert_on_known_employee"):
        return False
    exempt = cfg.get("face_exempt_zones")
    if isinstance(exempt, list) and len(exempt) > 0:
        if not event_zones:
            return False
        allowed = {str(z).strip().lower() for z in exempt if str(z).strip()}
        return all(str(z).strip().lower() in allowed for z in event_zones)
    return True
