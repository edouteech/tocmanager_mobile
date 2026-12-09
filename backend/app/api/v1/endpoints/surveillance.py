from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core.database import get_db
from app.schemas.surveillance import (
    CameraCreate,
    CameraOut,
    CameraUpdate,
    EdgeNodeCreate,
    EdgeNodeCreatedOut,
    EdgeNodeOut,
    EdgeNodeUpdate,
    VideoEventLookupRequest,
    VideoEventOut,
)
from app.services.surveillance_event_service import (
    get_video_event,
    list_video_events,
    lookup_video_events,
)
from app.services.surveillance_service import (
    create_camera,
    create_edge_node,
    delete_camera,
    delete_edge_node,
    list_cameras,
    list_edge_nodes,
    rotate_edge_node_token,
    update_camera,
    update_edge_node,
)
from app.services.tenant_context_service import TenantContext

router = APIRouter()

SURVEILLANCE_MANAGERS = ["owner", "store_admin", "manager"]
SURVEILLANCE_ADMINS = ["owner", "store_admin"]


@router.get("/edge-nodes", response_model=List[EdgeNodeOut])
def get_edge_nodes(
    magasin_id: Optional[str] = Query(None),
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return list_edge_nodes(db, ctx, magasin_id=magasin_id)


@router.post("/edge-nodes", response_model=EdgeNodeCreatedOut, status_code=status.HTTP_201_CREATED)
def post_edge_node(
    payload: EdgeNodeCreate,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_ADMINS)),
    db: Session = Depends(get_db),
):
    return create_edge_node(db, ctx, payload)


@router.patch("/edge-nodes/{node_id}", response_model=EdgeNodeOut)
def patch_edge_node(
    node_id: str,
    payload: EdgeNodeUpdate,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_ADMINS)),
    db: Session = Depends(get_db),
):
    return update_edge_node(db, ctx, node_id, payload)


@router.post("/edge-nodes/{node_id}/rotate-token", response_model=EdgeNodeCreatedOut)
def post_rotate_edge_token(
    node_id: str,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_ADMINS)),
    db: Session = Depends(get_db),
):
    return rotate_edge_node_token(db, ctx, node_id)


@router.delete("/edge-nodes/{node_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_edge_node(
    node_id: str,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_ADMINS)),
    db: Session = Depends(get_db),
):
    delete_edge_node(db, ctx, node_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/cameras", response_model=List[CameraOut])
def get_cameras(
    magasin_id: Optional[str] = Query(None),
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return list_cameras(db, ctx, magasin_id=magasin_id)


@router.post("/cameras", response_model=CameraOut, status_code=status.HTTP_201_CREATED)
def post_camera(
    payload: CameraCreate,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return create_camera(db, ctx, payload)


@router.patch("/cameras/{camera_id}", response_model=CameraOut)
def patch_camera(
    camera_id: str,
    payload: CameraUpdate,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return update_camera(db, ctx, camera_id, payload)


@router.delete("/cameras/{camera_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_camera(
    camera_id: str,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    delete_camera(db, ctx, camera_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/events", response_model=Any)
def get_events(
    magasin_id: Optional[str] = Query(None),
    camera_id: Optional[str] = Query(None),
    review_status: Optional[str] = Query(None),
    event_type: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=200),
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return list_video_events(
        db,
        ctx,
        magasin_id=magasin_id,
        camera_id=camera_id,
        review_status=review_status,
        event_type=event_type,
        page=page,
        limit=limit,
    )


@router.get("/events/{event_id}", response_model=VideoEventOut)
def get_event_detail(
    event_id: str,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return get_video_event(db, ctx, event_id)


@router.post("/events/lookup", response_model=Dict[str, Dict[str, Any]])
def post_events_lookup(
    payload: VideoEventLookupRequest,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return lookup_video_events(db, ctx, payload)
