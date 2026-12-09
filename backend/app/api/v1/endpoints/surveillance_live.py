from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.api import deps
from app.core.database import get_db
from app.schemas.surveillance_live import LiveStreamTokenOut, MediaMtxAuthRequest
from app.services.surveillance_live_service import (
    authorize_mediamtx_request,
    issue_live_stream_token,
)
from app.services.tenant_context_service import TenantContext

router = APIRouter()
SURVEILLANCE_MANAGERS = ["owner", "store_admin", "manager"]


@router.post("/cameras/{camera_id}/live-token", response_model=LiveStreamTokenOut)
def post_camera_live_token(
    camera_id: str,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return issue_live_stream_token(db, ctx, camera_id)


@router.post("/live/mediamtx-auth", response_model=Dict[str, Any])
def post_mediamtx_auth(
    payload: MediaMtxAuthRequest,
    x_webhook_secret: Optional[str] = Header(None, alias="X-Webhook-Secret"),
    db: Session = Depends(get_db),
):
    return authorize_mediamtx_request(db, payload, webhook_secret_header=x_webhook_secret)
