from datetime import timedelta
from typing import Any, Dict, List

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Camera, ClipRequest, EdgeNode, VideoEvent
from app.schemas.surveillance import (
    EdgeEventIngestRequest,
    EdgeHeartbeatRequest,
)
from app.services.surveillance_event_service import serialize_video_event
from app.services.surveillance_service import _serialize_camera
from app.services.video_recording_service import link_event_to_recording, normalize_utc

EDGE_DEDUP_SCAN_LIMIT = 100
CLIP_WINDOW_PADDING_SECONDS = 10


def process_edge_heartbeat(
    db: Session, node: EdgeNode, payload: EdgeHeartbeatRequest
) -> Dict[str, Any]:
    if payload.firmware_version is not None:
        clean_fw = payload.firmware_version.strip()
        if clean_fw:
            node.firmware_version = clean_fw

    updated_cameras = 0
    if payload.camera_statuses:
        cams = (
            db.query(Camera)
            .filter(
                Camera.boutique_id == node.boutique_id,
                Camera.magasin_id == node.magasin_id,
                Camera.is_active == True,
                Camera.stream_key.in_(list(payload.camera_statuses.keys())),
            )
            .all()
        )
        for cam in cams:
            next_status = payload.camera_statuses.get(cam.stream_key)
            if next_status and cam.status != next_status:
                cam.status = next_status
                updated_cameras += 1

    db.commit()
    db.refresh(node)
    return {
        "edge_node_id": node.id,
        "status": node.status,
        "last_heartbeat_at": node.last_heartbeat_at,
        "updated_cameras": updated_cameras,
    }


def list_edge_node_cameras(db: Session, node: EdgeNode) -> List[Dict[str, Any]]:
    cams = (
        db.query(Camera)
        .filter(
            Camera.boutique_id == node.boutique_id,
            Camera.magasin_id == node.magasin_id,
            Camera.is_active == True,
        )
        .order_by(Camera.name.asc())
        .all()
    )
    return [_serialize_camera(db, cam) for cam in cams]


def ingest_edge_event(
    db: Session, node: EdgeNode, payload: EdgeEventIngestRequest
) -> Dict[str, Any]:
    cam = (
        db.query(Camera)
        .filter(
            Camera.boutique_id == node.boutique_id,
            Camera.magasin_id == node.magasin_id,
            Camera.stream_key == payload.stream_key,
            Camera.is_active == True,
        )
        .first()
    )
    if not cam:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Caméra introuvable ou inactive pour ce stream_key.",
        )

    if payload.ended_at < payload.started_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ended_at doit être postérieur à started_at.",
        )

    if payload.external_event_id:
        recent = (
            db.query(VideoEvent)
            .filter(
                VideoEvent.boutique_id == node.boutique_id,
                VideoEvent.camera_id == cam.id,
                VideoEvent.source == "edge",
            )
            .order_by(VideoEvent.created_at.desc())
            .limit(EDGE_DEDUP_SCAN_LIMIT)
            .all()
        )
        existing = next(
            (
                ev
                for ev in recent
                if (ev.metadata_json or {}).get("external_event_id") == payload.external_event_id
            ),
            None,
        )
        if existing:
            return {
                "event": serialize_video_event(db, existing),
                "clip_request_id": None,
                "deduplicated": True,
            }

    meta = dict(payload.metadata_json or {})
    if payload.external_event_id:
        meta["external_event_id"] = payload.external_event_id

    alert_ts = normalize_utc(payload.alert_timestamp or payload.started_at)
    ev = VideoEvent(
        boutique_id=node.boutique_id,
        magasin_id=node.magasin_id,
        camera_id=cam.id,
        source="edge",
        event_type=payload.event_type,
        severity=payload.severity,
        started_at=payload.started_at,
        ended_at=payload.ended_at,
        alert_timestamp=alert_ts,
        metadata_json=meta,
        clip_status="requested" if payload.request_clip else "local_only",
        review_status="pending",
    )
    db.add(ev)
    db.flush()
    link_event_to_recording(
        db,
        ev,
        recording_id=payload.recording_id,
        explicit_offset=payload.alert_offset_seconds,
    )

    clip_req_id = None
    if payload.request_clip and ev.clip_status != "ready":
        pad = timedelta(seconds=CLIP_WINDOW_PADDING_SECONDS)
        clip_req = ClipRequest(
            boutique_id=node.boutique_id,
            magasin_id=node.magasin_id,
            camera_id=cam.id,
            video_event_id=ev.id,
            window_start=payload.started_at - pad,
            window_end=payload.ended_at + pad,
            status="pending",
        )
        db.add(clip_req)
        db.flush()
        clip_req_id = clip_req.id

    db.commit()
    db.refresh(ev)
    return {
        "event": serialize_video_event(db, ev),
        "clip_request_id": clip_req_id,
        "deduplicated": False,
    }


def fail_edge_clip_request(
    db: Session, node: EdgeNode, request_id: str, error_message: str
) -> Dict[str, Any]:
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

    clean_err = error_message.strip()[:1000]
    req.status = "failed"
    req.error_message = clean_err

    ev = (
        db.query(VideoEvent)
        .filter(VideoEvent.id == req.video_event_id, VideoEvent.boutique_id == node.boutique_id)
        .first()
    )
    if ev and ev.clip_status != "ready":
        ev.clip_status = "failed"
        meta = dict(ev.metadata_json or {})
        meta["clip_error"] = clean_err
        ev.metadata_json = meta

    db.commit()
    db.refresh(req)
    if ev:
        db.refresh(ev)
    return {
        "clip_request_id": req.id,
        "status": req.status,
        "error_message": req.error_message,
        "video_event_clip_status": ev.clip_status if ev else None,
    }
