from dataclasses import dataclass
import logging
import threading
from typing import Any, Callable, Dict, List, Optional, Sequence

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import UniformReference, VideoEvent, VideoRecording
from app.services.clip_analysis_service import VlmAnalysisResult, build_pos_prompt, parse_vlm_response
from app.services.face_embedder import FaceRecognitionBackend
from app.services.face_recognition_service import (
    FaceMatchSummary,
    identify_employees_in_frames,
    is_face_recognition_enabled,
    should_suppress_alert_for_faces,
)
from app.services.surveillance_clip_service import apply_rls_boutique
from app.services.uniform_embedder import UniformEmbedder
from app.services.uniform_recognition_service import (
    UniformMatchResult,
    match_uniform_for_boutique,
    should_suppress_alert_for_uniform,
)
from app.services.video_frame_extractor import (
    compute_frame_timestamps,
    extract_frames_from_video_bytes,
)
from app.services.video_recording_service import resolve_event_playback_source
from app.services.video_storage_service import read_clip_bytes
from app.services.vlm_providers import VlmProvider, get_vlm_provider

logger = logging.getLogger(__name__)
FrameExtractorFn = Callable[[bytes, Sequence[float]], List[bytes]]

_SEMAPHORE_LOCK = threading.Lock()
_SEMAPHORE_CAPACITY: Optional[int] = None
_VLM_SEMAPHORE: Optional[threading.BoundedSemaphore] = None


def _get_vlm_semaphore() -> threading.BoundedSemaphore:
    global _SEMAPHORE_CAPACITY, _VLM_SEMAPHORE
    cap = max(1, int(settings.SURVEILLANCE_VLM_CONCURRENCY or 1))
    with _SEMAPHORE_LOCK:
        if _VLM_SEMAPHORE is None or _SEMAPHORE_CAPACITY != cap:
            _SEMAPHORE_CAPACITY = cap
            _VLM_SEMAPHORE = threading.BoundedSemaphore(cap)
        return _VLM_SEMAPHORE


@dataclass(frozen=True)
class PreAnalysisOutcome:
    suppressed: bool
    suppression_reason: Optional[str]
    uniform_match: UniformMatchResult
    face_summary: FaceMatchSummary
    recognition_context: Dict[str, Any]


def should_schedule_event_analysis(db: Session, boutique_id: str) -> bool:
    if settings.SURVEILLANCE_VLM_ENABLED or is_face_recognition_enabled(db, boutique_id):
        return True
    return db.query(UniformReference.id).filter(UniformReference.boutique_id == boutique_id).first() is not None


def run_pre_vlm_recognition(
    db: Session,
    ev: VideoEvent,
    frames: Sequence[bytes],
    *,
    uniform_embedder: Optional[UniformEmbedder] = None,
    face_backend: Optional[FaceRecognitionBackend] = None,
) -> PreAnalysisOutcome:
    u_match = match_uniform_for_boutique(db, ev.boutique_id, frames, embedder=uniform_embedder)
    if not u_match.skipped_no_refs:
        ev.uniform_detected = u_match.detected
        ev.uniform_confidence = u_match.confidence

    f_sum = identify_employees_in_frames(db, ev.boutique_id, frames, backend=face_backend)
    if f_sum.enabled:
        ev.detected_employee_ids = [e.user_id for e in f_sum.recognized_employees]
        ev.detected_employee_names = [e.name for e in f_sum.recognized_employees]

    zones_cfg = ev.camera.zones_config if ev.camera else {}
    ev_zones = (ev.metadata_json or {}).get("frigate_zones") or []

    suppress_face = should_suppress_alert_for_faces(zones_cfg, ev_zones, f_sum)
    suppress_uniform = should_suppress_alert_for_uniform(zones_cfg, ev_zones, u_match)
    reason = None
    if suppress_face:
        names = ", ".join(e.name for e in f_sum.recognized_employees)
        reason = f"Alerte filtrée : employé(s) reconnu(s) ({names}) en zone autorisée."
    elif suppress_uniform:
        reason = "Alerte filtrée : uniforme employé détecté en zone autorisée."

    if reason:
        ev.review_status = "false_positive"
        ev.ai_category = "ras"
        ev.ai_summary = reason

    ctx: Dict[str, Any] = {}
    if ev.uniform_detected is not None:
        ctx["uniform_detected"] = ev.uniform_detected
        if ev.uniform_confidence is not None:
            ctx["uniform_confidence"] = ev.uniform_confidence
    if ev.detected_employee_names:
        ctx["detected_employees"] = list(ev.detected_employee_names)

    return PreAnalysisOutcome(
        suppressed=bool(reason),
        suppression_reason=reason,
        uniform_match=u_match,
        face_summary=f_sum,
        recognition_context=ctx,
    )


def _needs_recognition(
    db: Session, boutique_id: str, uniform_embedder: Optional[UniformEmbedder], face_backend: Optional[FaceRecognitionBackend]
) -> bool:
    if uniform_embedder is not None or face_backend is not None or is_face_recognition_enabled(db, boutique_id):
        return True
    return db.query(UniformReference.id).filter(UniformReference.boutique_id == boutique_id).first() is not None


def _extract_event_frames(
    db: Session, ev: VideoEvent, mp4_bytes: bytes, playback_mode: str,
    rec_id: Optional[str], frame_extractor: Optional[FrameExtractorFn],
) -> List[bytes]:
    max_duration = None
    if playback_mode == "recording" and rec_id:
        rec = db.query(VideoRecording.duration_seconds).filter(VideoRecording.id == rec_id).first()
        max_duration = rec[0] if rec else None
    ts_list = compute_frame_timestamps(
        ev.alert_offset_seconds,
        frames_count=settings.SURVEILLANCE_VLM_FRAMES_COUNT,
        max_duration=max_duration,
    )
    if frame_extractor is not None:
        return frame_extractor(mp4_bytes, ts_list)
    return extract_frames_from_video_bytes(
        mp4_bytes, ts_list, max_width=settings.SURVEILLANCE_VLM_FRAME_WIDTH
    )


def _set_ai_status(ev: VideoEvent, status: str) -> None:
    meta = dict(ev.metadata_json or {})
    meta["ai_status"] = status
    ev.metadata_json = meta


def analyze_video_event_pipeline(
    event_id: str,
    boutique_id: str,
    *,
    provider: Optional[VlmProvider] = None,
    db_session: Optional[Session] = None,
    frame_extractor: Optional[FrameExtractorFn] = None,
    uniform_embedder: Optional[UniformEmbedder] = None,
    face_backend: Optional[FaceRecognitionBackend] = None,
) -> Optional[VlmAnalysisResult]:
    """Run TOC-064/065 pre-VLM recognition then serialized local/cloud VLM analysis."""
    owns_session = db_session is None
    db = db_session or SessionLocal()
    try:
        apply_rls_boutique(db, boutique_id)
        ev = db.query(VideoEvent).filter(VideoEvent.id == event_id, VideoEvent.boutique_id == boutique_id).first()
        if not ev:
            return None

        need_recog = _needs_recognition(db, boutique_id, uniform_embedder, face_backend)
        if not settings.SURVEILLANCE_VLM_ENABLED and not need_recog:
            return None

        resolved = resolve_event_playback_source(db, ev)
        if not resolved:
            return None
        storage_key, _, playback_mode, _, rec_id = resolved
        mp4_bytes = read_clip_bytes(storage_key)

        active_provider = provider if provider is not None else (get_vlm_provider() if settings.SURVEILLANCE_VLM_ENABLED else None)
        wants_frames = need_recog or (active_provider is not None and hasattr(active_provider, "analyze_frames"))
        frames = _extract_event_frames(db, ev, mp4_bytes, playback_mode, rec_id, frame_extractor) if wants_frames else []

        outcome = run_pre_vlm_recognition(db, ev, frames, uniform_embedder=uniform_embedder, face_backend=face_backend)
        if outcome.suppressed:
            _set_ai_status(ev, "completed")
            db.commit()
            return None
        if not settings.SURVEILLANCE_VLM_ENABLED or active_provider is None:
            db.commit()
            return None

        _set_ai_status(ev, "processing")
        db.commit()

        max_bytes = max(1, int(settings.SURVEILLANCE_VLM_MAX_MB)) * 1024 * 1024
        use_frames = hasattr(active_provider, "analyze_frames") and len(frames) > 0
        payload_bytes = sum(len(f) for f in frames) if use_frames else len(mp4_bytes)
        if payload_bytes == 0 or payload_bytes > max_bytes:
            logger.warning("VLM analysis skipped for event=%s: payload empty or exceeds %s MB.", event_id, settings.SURVEILLANCE_VLM_MAX_MB)
            _set_ai_status(ev, "failed")
            db.commit()
            return None

        prompt = build_pos_prompt(ev.event_type, ev.metadata_json or {}, recognition_context=outcome.recognition_context)
        timeout_s = max(5, int(settings.SURVEILLANCE_VLM_TIMEOUT_S))
        try:
            with _get_vlm_semaphore():
                raw_reply = (
                    active_provider.analyze_frames(frames, prompt, timeout_s=timeout_s)
                    if use_frames
                    else active_provider.analyze_clip(mp4_bytes, prompt, timeout_s=timeout_s)
                )
        except Exception as vlm_exc:
            logger.warning("VLM inference failed for event=%s (pre-analysis preserved): %s", event_id, vlm_exc)
            _set_ai_status(ev, "failed")
            db.commit()
            return None
        result = parse_vlm_response(raw_reply)
        if result is None:
            _set_ai_status(ev, "failed")
            db.commit()
            return None

        ev.ai_summary = result.summary
        ev.ai_confidence = result.confidence
        ev.ai_category = result.category
        _set_ai_status(ev, "completed")
        db.commit()
        return result
    except Exception as exc:
        logger.warning("analyze_video_event_pipeline failed for event=%s: %s", event_id, exc)
        return None
    finally:
        if owns_session:
            db.close()
