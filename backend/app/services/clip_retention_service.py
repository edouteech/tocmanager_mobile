from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import AuditLog, Boutique, VideoEvent, VideoRecording
from app.services.surveillance_clip_service import apply_rls_boutique
from app.services.tenant_context_service import TenantContext
from app.services.video_storage_service import delete_video_clip

logger = logging.getLogger(__name__)


def _normalize_utc(value: Optional[datetime]) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def purge_expired_clips(
    db: Session,
    boutique_id: str,
    retention_days: Optional[int] = None,
    now: Optional[datetime] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Delete physical video clips older than retention_days and mark events expired."""
    days = max(
        1,
        int(
            retention_days
            if retention_days is not None
            else settings.SURVEILLANCE_CLIP_RETENTION_DAYS
        ),
    )
    ref_now = _normalize_utc(now)
    cutoff = ref_now - timedelta(days=days)

    apply_rls_boutique(db, boutique_id)
    events = (
        db.query(VideoEvent)
        .filter(
            VideoEvent.boutique_id == boutique_id,
            VideoEvent.clip_status == "ready",
            VideoEvent.created_at < cutoff,
        )
        .all()
    )

    scanned = len(events)
    expired_count = 0
    files_deleted = 0
    storage_errors = 0

    if dry_run:
        expired_count = scanned
    else:
        for ev in events:
            if ev.clip_storage_key:
                try:
                    if delete_video_clip(ev.clip_storage_key):
                        files_deleted += 1
                except Exception as exc:
                    logger.warning(
                        "Failed to delete expired clip for event=%s key=%s: %s",
                        ev.id,
                        ev.clip_storage_key,
                        exc,
                    )
                    storage_errors += 1
                    continue
            ev.clip_status = "expired"
            ev.clip_storage_key = None
            expired_count += 1
        db.commit()

    rec_res = _purge_expired_recordings(db, boutique_id, cutoff=cutoff, dry_run=dry_run)
    return {
        "boutique_id": boutique_id,
        "retention_days": days,
        "cutoff_at": cutoff,
        "dry_run": dry_run,
        "scanned": scanned + rec_res["scanned"],
        "expired_count": expired_count,
        "files_deleted": files_deleted + rec_res["files_deleted"],
        "storage_errors": storage_errors + rec_res["storage_errors"],
        "recordings_expired": rec_res["expired_count"],
        "recording_files_deleted": rec_res["files_deleted"],
    }


def _purge_expired_recordings(
    db: Session, boutique_id: str, *, cutoff: datetime, dry_run: bool
) -> Dict[str, int]:
    rows = (
        db.query(VideoRecording)
        .filter(
            VideoRecording.boutique_id == boutique_id,
            VideoRecording.status.in_(("ready", "recording")),
            VideoRecording.created_at < cutoff,
        )
        .all()
    )
    if dry_run:
        return {"scanned": len(rows), "expired_count": len(rows), "files_deleted": 0, "storage_errors": 0}
    expired_count = 0
    files_deleted = 0
    storage_errors = 0
    for rec in rows:
        if rec.storage_key:
            try:
                if delete_video_clip(rec.storage_key):
                    files_deleted += 1
            except Exception as exc:
                logger.warning("Failed to delete expired recording=%s: %s", rec.id, exc)
                storage_errors += 1
                continue
        rec.status = "expired"
        rec.storage_key = None
        expired_count += 1
        for ev in db.query(VideoEvent).filter(
            VideoEvent.boutique_id == boutique_id,
            VideoEvent.recording_id == rec.id,
            VideoEvent.clip_storage_key.is_(None),
            VideoEvent.clip_status == "ready",
        ).all():
            ev.clip_status = "expired"
    db.commit()
    return {
        "scanned": len(rows),
        "expired_count": expired_count,
        "files_deleted": files_deleted,
        "storage_errors": storage_errors,
    }


def purge_expired_clips_for_tenant(
    db: Session,
    ctx: TenantContext,
    retention_days: Optional[int] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Run retention purge for the current tenant and emit an AuditLog entry."""
    summary = purge_expired_clips(
        db,
        ctx.boutique.id,
        retention_days=retention_days,
        dry_run=dry_run,
    )
    if not dry_run:
        db.add(
            AuditLog(
                boutique_id=ctx.boutique.id,
                user_id=ctx.user.id,
                user_name=ctx.user.full_name or ctx.user.username,
                action="VIDEO_CLIP_RETENTION_PURGE",
                entity_type="video_event",
                entity_id=ctx.boutique.id,
                details={
                    "retention_days": summary["retention_days"],
                    "cutoff_at": summary["cutoff_at"].isoformat(),
                    "scanned": summary["scanned"],
                    "expired_count": summary["expired_count"],
                    "files_deleted": summary["files_deleted"],
                    "storage_errors": summary["storage_errors"],
                },
                created_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
    return summary


def purge_expired_clips_all_boutiques(
    db: Session,
    retention_days: Optional[int] = None,
    now: Optional[datetime] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Iterate active boutiques under RLS isolation and purge expired clips for each."""
    boutique_ids = [
        row[0]
        for row in db.query(Boutique.id).filter(Boutique.is_active == True).all()
    ]
    results: List[Dict[str, Any]] = []
    scanned = 0
    expired_count = 0
    files_deleted = 0
    storage_errors = 0

    for btq_id in boutique_ids:
        res = purge_expired_clips(
            db,
            btq_id,
            retention_days=retention_days,
            now=now,
            dry_run=dry_run,
        )
        results.append(res)
        scanned += res["scanned"]
        expired_count += res["expired_count"]
        files_deleted += res["files_deleted"]
        storage_errors += res["storage_errors"]

    return {
        "boutiques_processed": len(boutique_ids),
        "scanned": scanned,
        "expired_count": expired_count,
        "files_deleted": files_deleted,
        "storage_errors": storage_errors,
        "results": results,
    }
