import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models import (
    Camera,
    CashRegisterSession,
    ClipRequest,
    Decaissement,
    StoreSetting,
    Vente,
    VideoEvent,
)
from app.services.video_recording_service import link_event_to_recording

logger = logging.getLogger(__name__)
DEFAULT_DISCOUNT_THRESHOLD_PCT = 20.0
DEFAULT_CLIP_PADDING_SECONDS = 15


def _as_utc(value: Optional[datetime]) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _parse_hhmm(raw: Optional[str]) -> Optional[Tuple[int, int]]:
    if not raw or ":" not in raw:
        return None
    try:
        hh, mm = (int(p) for p in raw.strip().split(":", 1))
    except ValueError:
        return None
    return (hh, mm) if 0 <= hh <= 23 and 0 <= mm <= 59 else None


def _load_surveillance_settings(db: Session, boutique_id: str) -> Dict[str, Any]:
    rows = db.query(StoreSetting.key, StoreSetting.value).filter(
        StoreSetting.boutique_id == boutique_id,
        StoreSetting.key.in_([
            "surveillance_discount_threshold_pct",
            "surveillance_opening_hour",
            "surveillance_closing_hour",
            "surveillance_clip_padding_seconds",
        ]),
    ).all()
    kv = dict(rows)
    try:
        discount_pct = float(kv.get("surveillance_discount_threshold_pct") or DEFAULT_DISCOUNT_THRESHOLD_PCT)
    except (TypeError, ValueError):
        discount_pct = DEFAULT_DISCOUNT_THRESHOLD_PCT
    try:
        padding_s = max(5, min(120, int(kv.get("surveillance_clip_padding_seconds") or DEFAULT_CLIP_PADDING_SECONDS)))
    except (TypeError, ValueError):
        padding_s = DEFAULT_CLIP_PADDING_SECONDS
    return {
        "discount_pct": discount_pct,
        "opening_hm": _parse_hhmm(kv.get("surveillance_opening_hour")),
        "closing_hm": _parse_hhmm(kv.get("surveillance_closing_hour")),
        "padding_s": padding_s,
    }


def _is_after_hours(dt: datetime, open_hm: Optional[Tuple[int, int]], close_hm: Optional[Tuple[int, int]]) -> bool:
    if not open_hm or not close_hm:
        return False
    utc_dt = _as_utc(dt)
    mins = utc_dt.hour * 60 + utc_dt.minute
    open_m = open_hm[0] * 60 + open_hm[1]
    close_m = close_hm[0] * 60 + close_hm[1]
    if open_m == close_m:
        return False
    return (mins < open_m or mins >= close_m) if open_m < close_m else (close_m <= mins < open_m)


def _resolve_target_cameras(
    db: Session, boutique_id: str, magasin_id: Optional[str], prefer_location: str = "caisse"
) -> List[Camera]:
    if not magasin_id:
        return []
    cams = db.query(Camera).filter(
        Camera.boutique_id == boutique_id, Camera.magasin_id == magasin_id, Camera.is_active == True
    ).all()
    if not cams:
        return []
    return [c for c in cams if c.location == prefer_location] or cams


def _create_events_for_cameras(
    db: Session, *, boutique_id: str, magasin_id: Optional[str], event_type: str, severity: str,
    event_time: datetime, ref_attr: str, ref_value: str, metadata: Dict[str, Any], padding_s: int,
) -> int:
    cams = _resolve_target_cameras(db, boutique_id, magasin_id)
    if not cams:
        return 0
    ts = _as_utc(event_time)
    w_start, w_end = ts - timedelta(seconds=padding_s), ts + timedelta(seconds=padding_s)
    ref_col = getattr(VideoEvent, ref_attr)
    created = 0
    with db.begin_nested():
        for cam in cams:
            if db.query(VideoEvent.id).filter(
                VideoEvent.boutique_id == boutique_id, ref_col == ref_value,
                VideoEvent.event_type == event_type, VideoEvent.camera_id == cam.id,
            ).first():
                continue
            ev = VideoEvent(
                boutique_id=boutique_id, magasin_id=cam.magasin_id, camera_id=cam.id,
                source="pos_correlation", event_type=event_type, severity=severity,
                started_at=w_start, ended_at=w_end, alert_timestamp=ts, metadata_json=metadata,
                clip_status="requested", review_status="pending", **{ref_attr: ref_value},
            )
            db.add(ev)
            db.flush()
            if not link_event_to_recording(db, ev):
                db.add(ClipRequest(
                    boutique_id=boutique_id, magasin_id=cam.magasin_id, camera_id=cam.id,
                    video_event_id=ev.id, window_start=w_start, window_end=w_end, status="pending",
                ))
            created += 1
    return created


def _safe_emit(
    db: Session, *, boutique_id: str, magasin_id: Optional[str], event_type: str, severity: str,
    event_time: datetime, ref_attr: str, ref_value: str, metadata: Dict[str, Any],
) -> int:
    try:
        cfg = _load_surveillance_settings(db, boutique_id)
        return _create_events_for_cameras(
            db, boutique_id=boutique_id, magasin_id=magasin_id, event_type=event_type,
            severity=severity, event_time=event_time, ref_attr=ref_attr,
            ref_value=ref_value, metadata=metadata, padding_s=cfg["padding_s"],
        )
    except Exception as exc:
        logger.warning("video correlation %s skipped: %s", event_type, exc)
        return 0


def correlate_vente_created(db: Session, vente: Vente) -> int:
    try:
        cfg = _load_surveillance_settings(db, vente.boutique_id)
        discount = float(vente.discount_amount or 0.0)
        gross = float(vente.total_amount or 0.0) + discount
        discount_pct = (discount / gross * 100.0) if gross > 0 else 0.0
        meta = {
            "ticket_number": vente.ticket_number, "total_amount": float(vente.total_amount or 0.0),
            "discount_amount": discount, "discount_pct": round(discount_pct, 2), "user_name": vente.user_name,
        }
        created = 0
        if discount > 0 and discount_pct + 1e-6 >= cfg["discount_pct"]:
            created += _create_events_for_cameras(
                db, boutique_id=vente.boutique_id, magasin_id=vente.magasin_id,
                event_type="high_discount", severity="medium", event_time=vente.created_at,
                ref_attr="vente_sync_id", ref_value=vente.sync_id,
                metadata={**meta, "threshold_pct": cfg["discount_pct"]}, padding_s=cfg["padding_s"],
            )
        if _is_after_hours(vente.created_at, cfg["opening_hm"], cfg["closing_hm"]):
            created += _create_events_for_cameras(
                db, boutique_id=vente.boutique_id, magasin_id=vente.magasin_id,
                event_type="after_hours_sale", severity="high", event_time=vente.created_at,
                ref_attr="vente_sync_id", ref_value=vente.sync_id, metadata=meta, padding_s=cfg["padding_s"],
            )
        return created
    except Exception as exc:
        logger.warning("correlate_vente_created skipped: %s", exc)
        return 0


def correlate_vente_refunded(db: Session, vente: Vente, refunded_amount: float, reason: str, event_time: datetime) -> int:
    return _safe_emit(
        db, boutique_id=vente.boutique_id, magasin_id=vente.magasin_id,
        event_type="sale_refund", severity="high", event_time=event_time,
        ref_attr="vente_sync_id", ref_value=vente.sync_id,
        metadata={"ticket_number": vente.ticket_number, "refunded_amount": round(float(refunded_amount), 2), "reason": reason, "user_name": vente.user_name},
    )


def correlate_vente_cancelled(db: Session, vente: Vente, event_time: datetime) -> int:
    return _safe_emit(
        db, boutique_id=vente.boutique_id, magasin_id=vente.magasin_id,
        event_type="sale_cancelled", severity="high", event_time=event_time,
        ref_attr="vente_sync_id", ref_value=vente.sync_id,
        metadata={"ticket_number": vente.ticket_number, "total_amount": float(vente.total_amount or 0.0), "user_name": vente.user_name},
    )


def correlate_cash_session_opened(db: Session, session: CashRegisterSession) -> int:
    try:
        cfg = _load_surveillance_settings(db, session.boutique_id)
        if not _is_after_hours(session.opened_at, cfg["opening_hm"], cfg["closing_hm"]):
            return 0
        return _create_events_for_cameras(
            db, boutique_id=session.boutique_id, magasin_id=session.magasin_id,
            event_type="after_hours_cash_open", severity="high", event_time=session.opened_at,
            ref_attr="cash_session_id", ref_value=session.id,
            metadata={"opened_by": session.opened_by_name, "opening_balance": float(session.opening_balance or 0.0)},
            padding_s=cfg["padding_s"],
        )
    except Exception as exc:
        logger.warning("correlate_cash_session_opened skipped: %s", exc)
        return 0


def correlate_cash_session_closed(db: Session, session: CashRegisterSession) -> int:
    discrepancy = float(session.discrepancy or 0.0)
    if abs(discrepancy) <= 0.01:
        return 0
    return _safe_emit(
        db, boutique_id=session.boutique_id, magasin_id=session.magasin_id,
        event_type="cash_discrepancy", severity="high",
        event_time=session.closed_at or datetime.now(timezone.utc),
        ref_attr="cash_session_id", ref_value=session.id,
        metadata={"expected_cash": session.expected_cash, "declared_cash": session.declared_cash, "discrepancy": discrepancy, "closed_by": session.closed_by_name},
    )


def correlate_decaissement_created(db: Session, decaissement: Decaissement) -> int:
    try:
        cfg = _load_surveillance_settings(db, decaissement.boutique_id)
        ev_time = decaissement.date or decaissement.created_at
        if not _is_after_hours(ev_time, cfg["opening_hm"], cfg["closing_hm"]):
            return 0
        return _create_events_for_cameras(
            db, boutique_id=decaissement.boutique_id, magasin_id=decaissement.magasin_id,
            event_type="after_hours_expense", severity="high", event_time=ev_time,
            ref_attr="decaissement_sync_id", ref_value=decaissement.sync_id,
            metadata={"title": decaissement.title, "amount": float(decaissement.amount or 0.0), "category": decaissement.category, "user_name": decaissement.user_name},
            padding_s=cfg["padding_s"],
        )
    except Exception as exc:
        logger.warning("correlate_decaissement_created skipped: %s", exc)
        return 0
