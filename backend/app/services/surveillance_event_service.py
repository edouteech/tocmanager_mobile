from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Camera, Magasin, VideoEvent
from app.schemas.surveillance import VideoEventLookupRequest, VideoEventOut
from app.services.pagination_service import paginate_sqlalchemy
from app.services.tenant_context_service import TenantContext, resolve_read_magasin_id


def serialize_video_event(db: Session, event: VideoEvent) -> Dict[str, Any]:
    mag = db.query(Magasin.name).filter(Magasin.id == event.magasin_id).first()
    cam = db.query(Camera.name).filter(Camera.id == event.camera_id).first() if event.camera_id else None
    data = VideoEventOut.model_validate(event).model_dump(mode="json")
    data["magasin_name"] = mag[0] if mag else None
    data["camera_name"] = cam[0] if cam else None
    return data


def list_video_events(
    db: Session,
    ctx: TenantContext,
    magasin_id: Optional[str] = None,
    camera_id: Optional[str] = None,
    review_status: Optional[str] = None,
    event_type: Optional[str] = None,
    page: int = 1,
    limit: int = 25,
) -> Dict[str, Any]:
    eff_mag = magasin_id or resolve_read_magasin_id(ctx)
    base_q = db.query(VideoEvent).filter(VideoEvent.boutique_id == ctx.boutique.id)
    if eff_mag:
        base_q = base_q.filter(VideoEvent.magasin_id == eff_mag)
    filtered = base_q
    if camera_id:
        filtered = filtered.filter(VideoEvent.camera_id == camera_id)
    if review_status:
        filtered = filtered.filter(VideoEvent.review_status == review_status)
    if event_type:
        filtered = filtered.filter(VideoEvent.event_type == event_type)
    counts = dict(
        base_q.with_entities(VideoEvent.review_status, func.count(VideoEvent.id))
        .group_by(VideoEvent.review_status)
        .all()
    )
    summary = {
        "total": sum(counts.values()),
        "pending": int(counts.get("pending", 0)),
        "confirmed": int(counts.get("confirmed", 0)),
        "false_positive": int(counts.get("false_positive", 0)),
    }
    ordered = filtered.order_by(VideoEvent.started_at.desc())
    return paginate_sqlalchemy(
        ordered,
        page=page,
        limit=limit,
        summary=summary,
        serializer=lambda ev: serialize_video_event(db, ev),
    )


def get_video_event(db: Session, ctx: TenantContext, event_id: str) -> Dict[str, Any]:
    ev = (
        db.query(VideoEvent)
        .filter(VideoEvent.id == event_id, VideoEvent.boutique_id == ctx.boutique.id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Événement vidéo introuvable.")
    return serialize_video_event(db, ev)


def lookup_video_events(
    db: Session, ctx: TenantContext, payload: VideoEventLookupRequest
) -> Dict[str, Dict[str, Any]]:
    ventes_map: Dict[str, Any] = {}
    cash_map: Dict[str, Any] = {}
    dec_map: Dict[str, Any] = {}
    if payload.vente_sync_ids:
        rows = (
            db.query(VideoEvent)
            .filter(
                VideoEvent.boutique_id == ctx.boutique.id,
                VideoEvent.vente_sync_id.in_(payload.vente_sync_ids),
            )
            .all()
        )
        for row in rows:
            ventes_map.setdefault(row.vente_sync_id, serialize_video_event(db, row))
    if payload.cash_session_ids:
        rows = (
            db.query(VideoEvent)
            .filter(
                VideoEvent.boutique_id == ctx.boutique.id,
                VideoEvent.cash_session_id.in_(payload.cash_session_ids),
            )
            .all()
        )
        for row in rows:
            cash_map.setdefault(row.cash_session_id, serialize_video_event(db, row))
    if payload.decaissement_sync_ids:
        rows = (
            db.query(VideoEvent)
            .filter(
                VideoEvent.boutique_id == ctx.boutique.id,
                VideoEvent.decaissement_sync_id.in_(payload.decaissement_sync_ids),
            )
            .all()
        )
        for row in rows:
            dec_map.setdefault(row.decaissement_sync_id, serialize_video_event(db, row))
    return {"ventes": ventes_map, "cash_sessions": cash_map, "decaissements": dec_map}
