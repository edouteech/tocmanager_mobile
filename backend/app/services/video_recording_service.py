from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Camera, ClipRequest, EdgeNode, VideoEvent, VideoRecording
from app.models.common import generate_uuid
from app.schemas.surveillance_recording import VideoRecordingOut
from app.services.tenant_context_service import TenantContext, resolve_read_magasin_id
from app.services.video_recording_storage import store_recording_bytes


def normalize_utc(value: Optional[datetime]) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def compute_alert_offset_seconds(
    recording_started_at: datetime,
    alert_ts: datetime,
    recording_duration: Optional[float] = None,
) -> float:
    start = normalize_utc(recording_started_at)
    target = normalize_utc(alert_ts)
    offset = max(0.0, (target - start).total_seconds())
    if recording_duration is not None and recording_duration > 0:
        offset = min(offset, float(recording_duration))
    return round(offset, 2)


def _serialize_recording(db: Session, rec: VideoRecording) -> Dict[str, Any]:
    cam = db.query(Camera.name, Camera.stream_key).filter(Camera.id == rec.camera_id).first()
    data = VideoRecordingOut.model_validate(rec).model_dump(mode="json")
    data["camera_name"] = cam[0] if cam else None
    data["stream_key"] = cam[1] if cam else None
    return data


def resolve_recording_for_timestamp(
    db: Session, boutique_id: str, camera_id: Optional[str], alert_ts: datetime
) -> Optional[Tuple[VideoRecording, float]]:
    if not camera_id:
        return None
    target = normalize_utc(alert_ts)
    candidates = (
        db.query(VideoRecording)
        .filter(
            VideoRecording.boutique_id == boutique_id,
            VideoRecording.camera_id == camera_id,
            VideoRecording.status.in_(("recording", "ready")),
            VideoRecording.storage_key.isnot(None),
        )
        .order_by(VideoRecording.started_at.desc())
        .all()
    )
    for rec in candidates:
        rec_start = normalize_utc(rec.started_at)
        if target < rec_start:
            continue
        if rec.ended_at is not None and target > normalize_utc(rec.ended_at):
            continue
        return rec, compute_alert_offset_seconds(rec_start, target, rec.duration_seconds)
    return None


def link_event_to_recording(
    db: Session,
    ev: VideoEvent,
    recording_id: Optional[str] = None,
    explicit_offset: Optional[float] = None,
) -> bool:
    alert_ts = normalize_utc(ev.alert_timestamp or ev.started_at)
    ev.alert_timestamp = alert_ts
    rec: Optional[VideoRecording] = None
    offset: Optional[float] = explicit_offset

    if recording_id:
        rec = (
            db.query(VideoRecording)
            .filter(
                VideoRecording.id == recording_id,
                VideoRecording.boutique_id == ev.boutique_id,
                VideoRecording.camera_id == ev.camera_id,
                VideoRecording.status.in_(("recording", "ready")),
            )
            .first()
        )
        if not rec:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Enregistrement principal introuvable pour cette caméra.",
            )
        if offset is None:
            offset = compute_alert_offset_seconds(rec.started_at, alert_ts, rec.duration_seconds)
    else:
        resolved = resolve_recording_for_timestamp(db, ev.boutique_id, ev.camera_id, alert_ts)
        if resolved:
            rec, auto_offset = resolved
            if offset is None:
                offset = auto_offset

    if not rec:
        return False
    ev.recording_id = rec.id
    ev.alert_offset_seconds = max(0.0, round(float(offset or 0.0), 2))
    if rec.storage_key:
        ev.clip_status = "ready"
    return True


def _backfill_unlinked_events(db: Session, rec: VideoRecording) -> List[str]:
    rec_start = normalize_utc(rec.started_at)
    rec_end = normalize_utc(rec.ended_at) if rec.ended_at is not None else None
    unlinked = (
        db.query(VideoEvent)
        .filter(
            VideoEvent.boutique_id == rec.boutique_id,
            VideoEvent.camera_id == rec.camera_id,
            VideoEvent.recording_id.is_(None),
            VideoEvent.clip_status.in_(("requested", "local_only", "failed")),
        )
        .all()
    )
    linked_ids: List[str] = []
    for ev in unlinked:
        target = normalize_utc(ev.alert_timestamp or ev.started_at)
        if target < rec_start or (rec_end is not None and target > rec_end):
            continue
        ev.recording_id = rec.id
        ev.alert_timestamp = target
        ev.alert_offset_seconds = compute_alert_offset_seconds(rec_start, target, rec.duration_seconds)
        ev.clip_status = "ready"
        for req in db.query(ClipRequest).filter(
            ClipRequest.video_event_id == ev.id, ClipRequest.status == "pending"
        ).all():
            req.status = "completed"
        linked_ids.append(ev.id)
    return linked_ids


def upsert_edge_recording_segment(
    db: Session,
    node: EdgeNode,
    *,
    stream_key: str,
    raw_bytes: bytes,
    content_type: Optional[str],
    started_at: datetime,
    ended_at: Optional[datetime] = None,
    duration_seconds: Optional[float] = None,
    recording_id: Optional[str] = None,
    finalize: bool = False,
) -> Dict[str, Any]:
    cam = db.query(Camera).filter(
        Camera.boutique_id == node.boutique_id,
        Camera.magasin_id == node.magasin_id,
        Camera.stream_key == stream_key,
        Camera.is_active == True,
    ).first()
    if not cam:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Caméra introuvable ou inactive pour ce stream_key.")
    norm_start = normalize_utc(started_at)
    norm_end = normalize_utc(ended_at) if ended_at is not None else None
    if norm_end is not None and norm_end < norm_start:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ended_at doit être postérieur à started_at.")

    if recording_id:
        rec = db.query(VideoRecording).filter(
            VideoRecording.id == recording_id,
            VideoRecording.boutique_id == node.boutique_id,
            VideoRecording.camera_id == cam.id,
        ).first()
        if not rec:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Segment d'enregistrement introuvable.")
    else:
        rec = VideoRecording(
            id=generate_uuid(), boutique_id=node.boutique_id, magasin_id=node.magasin_id,
            camera_id=cam.id, started_at=norm_start, status="recording",
        )
        db.add(rec)

    rec.storage_key = store_recording_bytes(raw_bytes, content_type, node.boutique_id, cam.id, rec.id)
    rec.started_at = norm_start
    if norm_end is not None:
        rec.ended_at = norm_end
    if duration_seconds is not None:
        rec.duration_seconds = max(0.0, float(duration_seconds))
    elif norm_end is not None:
        rec.duration_seconds = round(max(0.0, (norm_end - norm_start).total_seconds()), 2)
    rec.file_size_bytes = len(raw_bytes)
    rec.status = "ready" if finalize else "recording"
    db.flush()
    linked_ids = _backfill_unlinked_events(db, rec)
    pending_ids = (
        [r[0] for r in db.query(VideoEvent.id).filter(
            VideoEvent.recording_id == rec.id, VideoEvent.boutique_id == node.boutique_id,
            VideoEvent.ai_summary.is_(None), VideoEvent.review_status == "pending",
        ).limit(20).all()] if finalize else []
    )
    db.commit()
    db.refresh(rec)
    payload = _serialize_recording(db, rec)
    payload["linked_events"] = len(linked_ids)
    payload["linked_event_ids"] = linked_ids
    payload["pending_analysis_event_ids"] = pending_ids
    return payload


def resolve_event_playback_source(
    db: Session, ev: VideoEvent
) -> Optional[Tuple[str, bool, str, Optional[float], Optional[str]]]:
    """Return (storage_key, in_progress, playback_mode, seek_offset, recording_id)."""
    if ev.recording_id:
        rec = db.query(VideoRecording).filter(
            VideoRecording.id == ev.recording_id,
            VideoRecording.boutique_id == ev.boutique_id,
            VideoRecording.status.in_(("recording", "ready")),
            VideoRecording.storage_key.isnot(None),
        ).first()
        if rec and rec.storage_key:
            offset = ev.alert_offset_seconds if ev.alert_offset_seconds is not None else 0.0
            return (rec.storage_key, rec.status == "recording", "recording", offset, rec.id)
    if ev.clip_status == "ready" and ev.clip_storage_key:
        return (ev.clip_storage_key, False, "clip", ev.alert_offset_seconds, None)
    return None


def list_recordings(
    db: Session, ctx: TenantContext, magasin_id: Optional[str] = None,
    camera_id: Optional[str] = None, limit: int = 50,
) -> List[Dict[str, Any]]:
    eff_mag = magasin_id or resolve_read_magasin_id(ctx)
    query = db.query(VideoRecording).filter(VideoRecording.boutique_id == ctx.boutique.id)
    if eff_mag:
        query = query.filter(VideoRecording.magasin_id == eff_mag)
    if camera_id:
        query = query.filter(VideoRecording.camera_id == camera_id)
    rows = query.order_by(VideoRecording.started_at.desc()).limit(max(1, min(limit, 200))).all()
    return [_serialize_recording(db, rec) for rec in rows]
