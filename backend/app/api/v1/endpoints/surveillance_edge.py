from typing import Any, Dict, List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.v1.endpoints.surveillance_clips import get_edge_node
from app.core.database import get_db
from app.models import EdgeNode
from app.schemas.surveillance import (
    CameraOut,
    ClipRequestFailRequest,
    EdgeEventIngestOut,
    EdgeEventIngestRequest,
    EdgeHeartbeatOut,
    EdgeHeartbeatRequest,
)
from app.services.surveillance_edge_service import (
    fail_edge_clip_request,
    ingest_edge_event,
    list_edge_node_cameras,
    process_edge_heartbeat,
)

router = APIRouter()


@router.post("/edge/heartbeat", response_model=EdgeHeartbeatOut)
def post_edge_heartbeat(
    payload: EdgeHeartbeatRequest,
    node: EdgeNode = Depends(get_edge_node),
    db: Session = Depends(get_db),
):
    return process_edge_heartbeat(db, node, payload)


@router.get("/edge/cameras", response_model=List[CameraOut])
def get_edge_cameras(
    node: EdgeNode = Depends(get_edge_node),
    db: Session = Depends(get_db),
):
    return list_edge_node_cameras(db, node)


@router.post("/edge/events", response_model=EdgeEventIngestOut, status_code=status.HTTP_201_CREATED)
def post_edge_event(
    payload: EdgeEventIngestRequest,
    node: EdgeNode = Depends(get_edge_node),
    db: Session = Depends(get_db),
):
    return ingest_edge_event(db, node, payload)


@router.post("/edge/clip-requests/{request_id}/fail", response_model=Dict[str, Any])
def post_edge_clip_failure(
    request_id: str,
    payload: ClipRequestFailRequest,
    node: EdgeNode = Depends(get_edge_node),
    db: Session = Depends(get_db),
):
    return fail_edge_clip_request(db, node, request_id, payload.error_message)
