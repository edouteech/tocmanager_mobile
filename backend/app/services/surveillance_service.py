import hashlib
import re
import secrets
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import AuditLog, Camera, EdgeNode, Magasin
from app.schemas.surveillance import (
    CameraCreate,
    CameraOut,
    CameraUpdate,
    EdgeNodeCreate,
    EdgeNodeCreatedOut,
    EdgeNodeOut,
    EdgeNodeUpdate,
)
from app.services.tenant_context_service import (
    TenantContext,
    resolve_operational_magasin,
    resolve_read_magasin_id,
)


def hash_edge_token(plain_token: str) -> str:
    return hashlib.sha256(plain_token.encode("utf-8")).hexdigest()


def generate_edge_token(boutique_id: str) -> str:
    return f"tm_edge_{boutique_id}_{secrets.token_urlsafe(32)}"


def _slug_part(value: str, fallback: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", (value or "").lower()).strip("_")
    return cleaned[:24] or fallback


def _build_unique_stream_key(
    db: Session, boutique_id: str, magasin: Magasin, cam_name: str
) -> str:
    mag_part = _slug_part(magasin.code or magasin.name, "mag")
    cam_part = _slug_part(cam_name, "cam")
    base = f"{mag_part}_{cam_part}"[:96]
    candidate = base
    while (
        db.query(Camera.id)
        .filter(Camera.boutique_id == boutique_id, Camera.stream_key == candidate)
        .first()
    ):
        candidate = f"{base}_{uuid.uuid4().hex[:4]}"
    return candidate


def _log_audit(
    db: Session, ctx: TenantContext, action: str, entity_type: str, entity_id: str, details: Dict[str, Any]
) -> None:
    db.add(
        AuditLog(
            boutique_id=ctx.boutique.id,
            user_id=ctx.user.id,
            user_name=ctx.user.full_name or ctx.user.username,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
            created_at=datetime.now(timezone.utc),
        )
    )


def _serialize_edge_node(db: Session, node: EdgeNode) -> Dict[str, Any]:
    mag = db.query(Magasin.name).filter(Magasin.id == node.magasin_id).first()
    data = EdgeNodeOut.model_validate(node).model_dump(mode="json")
    data["magasin_name"] = mag[0] if mag else None
    return data


def _serialize_camera(db: Session, cam: Camera) -> Dict[str, Any]:
    mag = db.query(Magasin.name).filter(Magasin.id == cam.magasin_id).first()
    data = CameraOut.model_validate(cam).model_dump(mode="json")
    data["magasin_name"] = mag[0] if mag else None
    return data


def list_edge_nodes(db: Session, ctx: TenantContext, magasin_id: Optional[str] = None) -> List[Dict[str, Any]]:
    eff_mag = magasin_id or resolve_read_magasin_id(ctx)
    query = db.query(EdgeNode).filter(EdgeNode.boutique_id == ctx.boutique.id)
    if eff_mag:
        query = query.filter(EdgeNode.magasin_id == eff_mag)
    return [_serialize_edge_node(db, n) for n in query.order_by(EdgeNode.created_at.desc()).all()]


def create_edge_node(db: Session, ctx: TenantContext, payload: EdgeNodeCreate) -> Dict[str, Any]:
    magasin = resolve_operational_magasin(db, ctx, body_magasin_id=payload.magasin_id, allow_warehouse=True)
    plain_token = generate_edge_token(ctx.boutique.id)
    node = EdgeNode(
        boutique_id=ctx.boutique.id,
        magasin_id=magasin.id,
        name=payload.name.strip(),
        api_token_hash=hash_edge_token(plain_token),
        firmware_version=payload.firmware_version.strip() if payload.firmware_version else None,
        status="offline",
        is_active=True,
    )
    db.add(node)
    db.flush()
    _log_audit(db, ctx, "EDGE_NODE_CREATE", "edge_node", node.id, {"name": node.name, "magasin_id": magasin.id})
    db.commit()
    db.refresh(node)
    base = _serialize_edge_node(db, node)
    return EdgeNodeCreatedOut(**base, plain_api_token=plain_token).model_dump(mode="json")


def update_edge_node(db: Session, ctx: TenantContext, node_id: str, payload: EdgeNodeUpdate) -> Dict[str, Any]:
    node = db.query(EdgeNode).filter(EdgeNode.id == node_id, EdgeNode.boutique_id == ctx.boutique.id).first()
    if not node:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Boîtier introuvable.")
    if payload.name is not None:
        node.name = payload.name.strip()
    if payload.firmware_version is not None:
        node.firmware_version = payload.firmware_version.strip() or None
    if payload.is_active is not None:
        node.is_active = payload.is_active
    _log_audit(db, ctx, "EDGE_NODE_UPDATE", "edge_node", node.id, {"name": node.name})
    db.commit()
    db.refresh(node)
    return _serialize_edge_node(db, node)


def rotate_edge_node_token(db: Session, ctx: TenantContext, node_id: str) -> Dict[str, Any]:
    node = db.query(EdgeNode).filter(EdgeNode.id == node_id, EdgeNode.boutique_id == ctx.boutique.id).first()
    if not node:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Boîtier introuvable.")
    plain_token = generate_edge_token(ctx.boutique.id)
    node.api_token_hash = hash_edge_token(plain_token)
    _log_audit(db, ctx, "EDGE_NODE_ROTATE_TOKEN", "edge_node", node.id, {"name": node.name})
    db.commit()
    db.refresh(node)
    base = _serialize_edge_node(db, node)
    return EdgeNodeCreatedOut(**base, plain_api_token=plain_token).model_dump(mode="json")


def delete_edge_node(db: Session, ctx: TenantContext, node_id: str) -> None:
    node = db.query(EdgeNode).filter(EdgeNode.id == node_id, EdgeNode.boutique_id == ctx.boutique.id).first()
    if not node:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Boîtier introuvable.")
    _log_audit(db, ctx, "EDGE_NODE_DELETE", "edge_node", node.id, {"name": node.name})
    db.delete(node)
    db.commit()


def list_cameras(db: Session, ctx: TenantContext, magasin_id: Optional[str] = None) -> List[Dict[str, Any]]:
    eff_mag = magasin_id or resolve_read_magasin_id(ctx)
    query = db.query(Camera).filter(Camera.boutique_id == ctx.boutique.id)
    if eff_mag:
        query = query.filter(Camera.magasin_id == eff_mag)
    return [_serialize_camera(db, c) for c in query.order_by(Camera.created_at.desc()).all()]


def create_camera(db: Session, ctx: TenantContext, payload: CameraCreate) -> Dict[str, Any]:
    magasin = resolve_operational_magasin(db, ctx, body_magasin_id=payload.magasin_id, allow_warehouse=True)
    if payload.edge_node_id:
        node = db.query(EdgeNode).filter(
            EdgeNode.id == payload.edge_node_id, EdgeNode.boutique_id == ctx.boutique.id, EdgeNode.magasin_id == magasin.id
        ).first()
        if not node:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Boîtier introuvable dans ce magasin.")
    stream_key = payload.stream_key or _build_unique_stream_key(db, ctx.boutique.id, magasin, payload.name)
    dup = db.query(Camera.id).filter(Camera.boutique_id == ctx.boutique.id, Camera.stream_key == stream_key).first()
    if dup:
        raise HTTPException(status_code=400, detail="Ce stream_key existe déjà dans cette boutique.")
    cam = Camera(
        boutique_id=ctx.boutique.id, magasin_id=magasin.id, edge_node_id=payload.edge_node_id,
        name=payload.name.strip(), location=payload.location, stream_key=stream_key,
        zones_config=payload.zones_config, is_active=payload.is_active, status="offline",
    )
    db.add(cam)
    db.flush()
    _log_audit(db, ctx, "CAMERA_CREATE", "camera", cam.id, {"name": cam.name, "magasin_id": magasin.id, "location": cam.location})
    db.commit()
    db.refresh(cam)
    return _serialize_camera(db, cam)


def update_camera(db: Session, ctx: TenantContext, camera_id: str, payload: CameraUpdate) -> Dict[str, Any]:
    cam = db.query(Camera).filter(Camera.id == camera_id, Camera.boutique_id == ctx.boutique.id).first()
    if not cam:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Caméra introuvable.")
    if payload.edge_node_id is not None:
        if payload.edge_node_id:
            node = db.query(EdgeNode).filter(EdgeNode.id == payload.edge_node_id, EdgeNode.boutique_id == ctx.boutique.id).first()
            if not node:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Boîtier introuvable.")
        cam.edge_node_id = payload.edge_node_id or None
    if payload.name is not None:
        cam.name = payload.name.strip()
    if payload.location is not None:
        cam.location = payload.location
    if payload.stream_key is not None:
        dup = db.query(Camera.id).filter(
            Camera.boutique_id == ctx.boutique.id, Camera.stream_key == payload.stream_key.strip(), Camera.id != cam.id
        ).first()
        if dup:
            raise HTTPException(status_code=400, detail="Ce stream_key est déjà utilisé.")
        cam.stream_key = payload.stream_key.strip()
    if payload.zones_config is not None:
        cam.zones_config = payload.zones_config
    if payload.is_active is not None:
        cam.is_active = payload.is_active
    if payload.status is not None:
        cam.status = payload.status
    _log_audit(db, ctx, "CAMERA_UPDATE", "camera", cam.id, {"name": cam.name, "location": cam.location})
    db.commit()
    db.refresh(cam)
    return _serialize_camera(db, cam)


def delete_camera(db: Session, ctx: TenantContext, camera_id: str) -> None:
    cam = db.query(Camera).filter(Camera.id == camera_id, Camera.boutique_id == ctx.boutique.id).first()
    if not cam:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Caméra introuvable.")
    _log_audit(db, ctx, "CAMERA_DELETE", "camera", cam.id, {"name": cam.name})
    db.delete(cam)
    db.commit()
