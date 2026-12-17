from typing import Any, Dict, List, Optional
from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, Header, HTTPException, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core.config import settings
from app.core.database import get_db
from app.models import EdgeNode, VideoEvent
from app.schemas.surveillance import (
    ClipPlaybackTokenOut,
    ClipPurgeOut,
    ClipPurgeRequest,
    ClipRequestOut,
    VideoEventOut,
    VideoEventReviewRequest,
)
from app.services.clip_analysis_service import analyze_video_event_clip
from app.services.clip_retention_service import purge_expired_clips_for_tenant
from app.services.surveillance_clip_service import (
    apply_rls_boutique,
    authenticate_edge_node,
    complete_edge_clip_upload,
    create_clip_playback_token,
    list_pending_clip_requests,
    review_video_event,
    upload_test_clip_for_event,
    verify_clip_playback_token,
)
from app.services.video_recording_service import resolve_event_playback_source
from app.services.video_recording_storage import build_recording_range_response
from app.services.video_storage_service import build_clip_range_response

router = APIRouter()
SURVEILLANCE_MANAGERS = ["owner", "store_admin", "manager"]
SURVEILLANCE_ADMINS = ["owner", "store_admin"]


def get_edge_node(
    x_edge_token: Optional[str] = Header(None, alias="X-Edge-Token"),
    db: Session = Depends(get_db),
) -> EdgeNode:
    if not x_edge_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="En-tête X-Edge-Token requis.")
    return authenticate_edge_node(db, x_edge_token)


@router.get("/edge/clip-requests", response_model=List[ClipRequestOut])
def get_edge_clip_requests(
    node: EdgeNode = Depends(get_edge_node),
    db: Session = Depends(get_db),
):
    return list_pending_clip_requests(db, node)


@router.post("/edge/clip-requests/{request_id}/upload", response_model=Dict[str, Any])
async def post_edge_clip_upload(
    request_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    node: EdgeNode = Depends(get_edge_node),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    ev = complete_edge_clip_upload(db, node, request_id, raw_bytes, file.content_type or "video/mp4")
    if settings.SURVEILLANCE_VLM_ENABLED:
        background_tasks.add_task(analyze_video_event_clip, ev.id, ev.boutique_id)
    return {"video_event_id": ev.id, "clip_status": ev.clip_status, "clip_storage_key": ev.clip_storage_key}


@router.post("/events/purge-expired", response_model=ClipPurgeOut)
def post_purge_expired_clips(
    payload: ClipPurgeRequest = Body(default_factory=ClipPurgeRequest),
    ctx=Depends(deps.require_tenant_role(SURVEILLANCE_ADMINS)),
    db: Session = Depends(get_db),
):
    return purge_expired_clips_for_tenant(
        db,
        ctx,
        retention_days=payload.retention_days,
        dry_run=payload.dry_run,
    )


@router.post("/events/{event_id}/clip/upload", response_model=VideoEventOut)
async def post_admin_test_clip_upload(
    event_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    ctx=Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    ev, serialized = upload_test_clip_for_event(db, ctx, event_id, raw_bytes, file.content_type or "video/mp4")
    if settings.SURVEILLANCE_VLM_ENABLED:
        background_tasks.add_task(analyze_video_event_clip, ev.id, ev.boutique_id)
    return serialized


@router.post("/events/{event_id}/clip-token", response_model=ClipPlaybackTokenOut)
def post_clip_playback_token(
    event_id: str,
    ctx=Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return create_clip_playback_token(db, ctx, event_id)


@router.get("/events/{event_id}/clip")
def stream_event_clip(
    event_id: str,
    request: Request,
    token: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    if token:
        boutique_id = verify_clip_playback_token(token, event_id)
        apply_rls_boutique(db, boutique_id)
    else:
        auth_header = request.headers.get("Authorization") or ""
        if not auth_header.startswith("Bearer "):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentification requise.")
        bearer = auth_header[len("Bearer "):].strip()
        ctx = deps.get_tenant_context(
            request=request,
            x_boutique_id=request.headers.get("X-Boutique-Id"),
            x_magasin_id=request.headers.get("X-Magasin-Id"),
            db=db,
            token=bearer,
        )
        deps.require_tenant_role(SURVEILLANCE_MANAGERS)(ctx=ctx)
        boutique_id = ctx.boutique.id

    ev = (
        db.query(VideoEvent)
        .filter(VideoEvent.id == event_id, VideoEvent.boutique_id == boutique_id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip vidéo indisponible.")
    resolved = resolve_event_playback_source(db, ev)
    if not resolved:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip vidéo indisponible.")
    storage_key, in_progress, playback_mode, _, _ = resolved
    if playback_mode == "recording":
        return build_recording_range_response(storage_key, request.headers.get("Range"), in_progress=in_progress)
    return build_clip_range_response(storage_key, request.headers.get("Range"))


@router.post("/events/{event_id}/review", response_model=VideoEventOut)
def post_review_event(
    event_id: str,
    payload: VideoEventReviewRequest,
    ctx=Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return review_video_event(db, ctx, event_id, payload)
