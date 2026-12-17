from datetime import datetime, timedelta, timezone
import hmac
from typing import Any, Dict, List, Tuple

from fastapi import HTTPException, status
from jose import JWTError, jwt
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import AuditLog, Camera, ClipRequest, EdgeNode, VideoEvent
from app.schemas.surveillance import ClipPlaybackTokenOut, ClipRequestOut, VideoEventReviewRequest
from app.services.surveillance_event_service import serialize_video_event
from app.services.surveillance_service import hash_edge_token
from app.services.tenant_context_service import TenantContext
from app.services.video_recording_service import resolve_event_playback_source
from app.services.video_storage_service import store_video_clip


def _extract_boutique_from_edge_token(raw_token: str) -> str:
    if not raw_token or not raw_token.startswith("tm_edge_"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token boîtier invalide.")
    rest = raw_token[len("tm_edge_"):]
    if "_" not in rest:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Format de token boîtier invalide.")
    boutique_id, _ = rest.split("_", 1)
    if not boutique_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Boutique manquante dans le token.")
    return boutique_id


def apply_rls_boutique(db: Session, boutique_id: str) -> None:
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.current_boutique_id', :btq_id, true)"),
            {"btq_id": boutique_id},
        )


def authenticate_edge_node(db: Session, raw_token: str) -> EdgeNode:
    boutique_id = _extract_boutique_from_edge_token(raw_token)
    apply_rls_boutique(db, boutique_id)
    token_hash = hash_edge_token(raw_token)
    nodes = (
        db.query(EdgeNode)
        .filter(EdgeNode.boutique_id == boutique_id, EdgeNode.is_active == True)
        .all()
    )
    matched = next((n for n in nodes if hmac.compare_digest(n.api_token_hash, token_hash)), None)
    if not matched:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Boîtier non autorisé ou inactif.")
    matched.last_heartbeat_at = datetime.now(timezone.utc)
    matched.status = "online"
    db.commit()
    db.refresh(matched)
    return matched


def list_pending_clip_requests(db: Session, node: EdgeNode) -> List[Dict[str, Any]]:
    rows = (
        db.query(ClipRequest)
        .filter(
            ClipRequest.boutique_id == node.boutique_id,
            ClipRequest.magasin_id == node.magasin_id,
            ClipRequest.status == "pending",
        )
        .order_by(ClipRequest.created_at.asc())
        .all()
    )
    results: List[Dict[str, Any]] = []
    for row in rows:
        cam = db.query(Camera).filter(Camera.id == row.camera_id).first()
        data = ClipRequestOut.model_validate(row).model_dump(mode="json")
        data["camera_name"] = cam.name if cam else None
        data["stream_key"] = cam.stream_key if cam else None
        results.append(data)
    return results


def complete_edge_clip_upload(
    db: Session, node: EdgeNode, request_id: str, raw_bytes: bytes, content_type: str
) -> VideoEvent:
    req = (
        db.query(ClipRequest)
        .filter(ClipRequest.id == request_id, ClipRequest.boutique_id == node.boutique_id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demande de clip introuvable.")
    if req.magasin_id != node.magasin_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ce boîtier n'appartient pas au magasin de cette demande de clip.",
        )

    ev = db.query(VideoEvent).filter(VideoEvent.id == req.video_event_id).first()
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Événement vidéo introuvable.")

    storage_key = store_video_clip(raw_bytes, content_type, node.boutique_id, ev.id)
    req.status = "completed"
    req.error_message = None
    ev.clip_storage_key = storage_key
    ev.clip_status = "ready"
    db.commit()
    db.refresh(ev)
    return ev


def upload_test_clip_for_event(
    db: Session, ctx: TenantContext, event_id: str, raw_bytes: bytes, content_type: str
) -> Tuple[VideoEvent, Dict[str, Any]]:
    ev = (
        db.query(VideoEvent)
        .filter(VideoEvent.id == event_id, VideoEvent.boutique_id == ctx.boutique.id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Événement vidéo introuvable.")

    storage_key = store_video_clip(raw_bytes, content_type, ctx.boutique.id, ev.id)
    ev.clip_storage_key = storage_key
    ev.clip_status = "ready"
    pending_reqs = db.query(ClipRequest).filter(
        ClipRequest.video_event_id == ev.id, ClipRequest.status == "pending"
    ).all()
    for req in pending_reqs:
        req.status = "completed"

    db.add(
        AuditLog(
            boutique_id=ctx.boutique.id,
            user_id=ctx.user.id,
            user_name=ctx.user.full_name or ctx.user.username,
            action="VIDEO_CLIP_TEST_UPLOAD",
            entity_type="video_event",
            entity_id=ev.id,
            details={"storage_key": storage_key},
            created_at=datetime.now(timezone.utc),
        )
    )
    db.commit()
    db.refresh(ev)
    return ev, serialize_video_event(db, ev)


def create_clip_playback_token(
    db: Session, ctx: TenantContext, event_id: str
) -> ClipPlaybackTokenOut:
    ev = (
        db.query(VideoEvent)
        .filter(VideoEvent.id == event_id, VideoEvent.boutique_id == ctx.boutique.id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Événement vidéo introuvable.")
    resolved = resolve_event_playback_source(db, ev)
    if not resolved:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Clip vidéo pas encore disponible.")
    _, _, playback_mode, seek_offset, rec_id = resolved

    ttl = max(30, int(settings.SURVEILLANCE_CLIP_TOKEN_TTL_SECONDS))
    expire = datetime.now(timezone.utc) + timedelta(seconds=ttl)
    token = jwt.encode(
        {
            "exp": expire,
            "type": "clip_playback",
            "sub": str(ctx.user.id),
            "boutique_id": ctx.boutique.id,
            "event_id": ev.id,
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    db.add(
        AuditLog(
            boutique_id=ctx.boutique.id,
            user_id=ctx.user.id,
            user_name=ctx.user.full_name or ctx.user.username,
            action="VIDEO_CLIP_ACCESS",
            entity_type="video_event",
            entity_id=ev.id,
            details={"event_type": ev.event_type},
            created_at=datetime.now(timezone.utc),
        )
    )
    db.commit()
    return ClipPlaybackTokenOut(
        token=token,
        playback_url=f"{settings.API_V1_STR}/surveillance/events/{ev.id}/clip?token={token}",
        expires_in=ttl,
        seek_offset_seconds=seek_offset,
        recording_id=rec_id,
        playback_mode=playback_mode,
    )


def verify_clip_playback_token(token: str, expected_event_id: str) -> str:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token de lecture invalide ou expiré.")
    if payload.get("type") != "clip_playback" or payload.get("event_id") != expected_event_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Token non autorisé pour ce clip.")
    boutique_id = str(payload.get("boutique_id") or "")
    if not boutique_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token de lecture incomplet.")
    return boutique_id


def review_video_event(
    db: Session, ctx: TenantContext, event_id: str, payload: VideoEventReviewRequest
) -> Dict[str, Any]:
    ev = (
        db.query(VideoEvent)
        .filter(VideoEvent.id == event_id, VideoEvent.boutique_id == ctx.boutique.id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Événement vidéo introuvable.")

    now = datetime.now(timezone.utc)
    uname = ctx.user.full_name or ctx.user.username
    ev.review_status = payload.review_status
    ev.review_notes = payload.review_notes.strip() if payload.review_notes else None
    ev.reviewed_by_user_id = ctx.user.id
    ev.reviewed_by_name = uname
    ev.reviewed_at = now

    db.add(
        AuditLog(
            boutique_id=ctx.boutique.id,
            user_id=ctx.user.id,
            user_name=uname,
            action="VIDEO_EVENT_REVIEW",
            entity_type="video_event",
            entity_id=ev.id,
            details={"review_status": ev.review_status, "notes": ev.review_notes},
            created_at=now,
        )
    )
    db.commit()
    db.refresh(ev)
    return serialize_video_event(db, ev)
