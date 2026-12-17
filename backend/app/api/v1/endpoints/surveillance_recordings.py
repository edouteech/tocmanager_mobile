from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.endpoints.surveillance_clips import get_edge_node
from app.core.database import get_db
from app.models import EdgeNode, VideoRecording
from app.schemas.surveillance_recording import VideoRecordingOut
from app.services.alert_analysis_pipeline import (
    analyze_video_event_pipeline,
    should_schedule_event_analysis,
)
from app.services.tenant_context_service import TenantContext
from app.services.video_recording_service import list_recordings, upsert_edge_recording_segment
from app.services.video_recording_storage import build_recording_range_response

router = APIRouter()
SURVEILLANCE_MANAGERS = ["owner", "store_admin", "manager"]


@router.post("/edge/recordings/upload", response_model=Dict[str, Any])
async def post_edge_recording_upload(
    background_tasks: BackgroundTasks,
    stream_key: str = Form(...),
    started_at: datetime = Form(...),
    ended_at: Optional[datetime] = Form(None),
    duration_seconds: Optional[float] = Form(None),
    recording_id: Optional[str] = Form(None),
    finalize: bool = Form(False),
    file: UploadFile = File(...),
    node: EdgeNode = Depends(get_edge_node),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    res = upsert_edge_recording_segment(
        db,
        node,
        stream_key=stream_key.strip(),
        raw_bytes=raw_bytes,
        content_type=file.content_type or "video/mp4",
        started_at=started_at,
        ended_at=ended_at,
        duration_seconds=duration_seconds,
        recording_id=recording_id.strip() if recording_id else None,
        finalize=finalize,
    )
    linked_ids = res.get("linked_event_ids") or []
    pending_ids = res.get("pending_analysis_event_ids") or []
    to_analyze = list(dict.fromkeys([*linked_ids, *pending_ids]))
    if to_analyze and should_schedule_event_analysis(db, node.boutique_id):
        for ev_id in to_analyze:
            background_tasks.add_task(analyze_video_event_pipeline, ev_id, node.boutique_id)
    return res


@router.get("/recordings", response_model=List[VideoRecordingOut])
def get_recordings(
    magasin_id: Optional[str] = Query(None),
    camera_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return list_recordings(db, ctx, magasin_id=magasin_id, camera_id=camera_id, limit=limit)


@router.get("/recordings/{recording_id}/stream")
def stream_recording(
    recording_id: str,
    request: Request,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(VideoRecording)
        .filter(
            VideoRecording.id == recording_id,
            VideoRecording.boutique_id == ctx.boutique.id,
        )
        .first()
    )
    if not rec or rec.status not in ("recording", "ready") or not rec.storage_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enregistrement indisponible.")
    return build_recording_range_response(
        rec.storage_key,
        request.headers.get("Range"),
        in_progress=(rec.status == "recording"),
    )
