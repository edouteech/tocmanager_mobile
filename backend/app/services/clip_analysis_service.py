import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.vlm_providers import VlmProvider, get_vlm_provider

logger = logging.getLogger(__name__)
VALID_AI_CATEGORIES = {"suspicion_vol", "anomalie_caisse", "intrusion", "ras"}


@dataclass(frozen=True)
class VlmAnalysisResult:
    summary: str
    confidence: int
    category: str


def build_pos_prompt(
    event_type: str,
    metadata: Optional[Dict[str, Any]] = None,
    recognition_context: Optional[Dict[str, Any]] = None,
) -> str:
    ctx_json = json.dumps(metadata or {}, ensure_ascii=False)
    recog_line = ""
    if recognition_context:
        recog_line = f"Contexte reconnaissance locale : {json.dumps(recognition_context, ensure_ascii=False)}\n"
    return (
        "Tu es un assistant d'analyse de vidéosurveillance pour une boutique commerciale.\n"
        f"Type d'alerte POS : {event_type}\n"
        f"Contexte métier : {ctx_json}\n"
        f"{recog_line}"
        "Analyse cette séquence et réponds UNIQUEMENT par un objet JSON valide avec ces clés :\n"
        '{"summary": "<résumé factuel court en français>", '
        '"confidence": <entier entre 0 et 100>, '
        '"category": "<suspicion_vol|anomalie_caisse|intrusion|ras>"}'
    )


def parse_vlm_response(raw_text: str) -> Optional[VlmAnalysisResult]:
    if not raw_text or not isinstance(raw_text, str):
        return None
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    elif not cleaned.startswith("{"):
        brace_match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(0).strip()

    try:
        parsed = json.loads(cleaned)
    except (ValueError, TypeError):
        return None

    if not isinstance(parsed, dict):
        return None
    summary = str(parsed.get("summary") or "").strip()
    if not summary:
        return None
    try:
        conf_int = max(0, min(100, int(round(float(parsed.get("confidence"))))))
    except (TypeError, ValueError):
        return None
    raw_cat = str(parsed.get("category") or "ras").strip().lower()
    category = raw_cat if raw_cat in VALID_AI_CATEGORIES else "ras"
    return VlmAnalysisResult(summary=summary[:1000], confidence=conf_int, category=category)


def analyze_clip_bytes(
    mp4_bytes: bytes,
    event_type: str,
    metadata: Optional[Dict[str, Any]] = None,
    provider: Optional[VlmProvider] = None,
    recognition_context: Optional[Dict[str, Any]] = None,
) -> Optional[VlmAnalysisResult]:
    max_bytes = max(1, int(settings.SURVEILLANCE_VLM_MAX_MB)) * 1024 * 1024
    if not mp4_bytes or len(mp4_bytes) > max_bytes:
        logger.warning("VLM analysis skipped: clip empty or exceeds %s MB limit.", settings.SURVEILLANCE_VLM_MAX_MB)
        return None

    active_provider = provider or get_vlm_provider()
    prompt = build_pos_prompt(event_type, metadata, recognition_context=recognition_context)
    try:
        raw_reply = active_provider.analyze_clip(
            mp4_bytes, prompt, timeout_s=max(5, int(settings.SURVEILLANCE_VLM_TIMEOUT_S))
        )
    except Exception as exc:
        logger.warning("VLM provider error for event_type=%s: %s", event_type, exc)
        return None

    result = parse_vlm_response(raw_reply)
    if result is None:
        logger.warning("VLM returned malformed payload for event_type=%s.", event_type)
    return result


def analyze_video_event_clip(
    event_id: str,
    boutique_id: str,
    provider: Optional[VlmProvider] = None,
    db_session: Optional[Session] = None,
) -> Optional[VlmAnalysisResult]:
    """Delegate to the unified pre-recognition + CPU VLM pipeline."""
    from app.services.alert_analysis_pipeline import analyze_video_event_pipeline

    return analyze_video_event_pipeline(
        event_id,
        boutique_id,
        provider=provider,
        db_session=db_session,
    )
