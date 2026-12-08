import base64
import json
from typing import Protocol

import httpx

from app.core.config import settings


class VlmProvider(Protocol):
    """Abstract video-language model provider for analyzing short MP4 surveillance clips."""

    def analyze_clip(self, mp4_bytes: bytes, prompt: str, timeout_s: int) -> str:
        ...


class MockVlmProvider:
    """Deterministic local provider used in automated tests and offline CLI dry-runs."""

    def analyze_clip(self, mp4_bytes: bytes, prompt: str, timeout_s: int) -> str:
        _ = (mp4_bytes, timeout_s)
        category = "anomalie_caisse" if "cash" in prompt or "sale" in prompt else "ras"
        return json.dumps(
            {
                "summary": "Analyse simulée : activité détectée devant la caisse durant la fenêtre POS.",
                "confidence": 82,
                "category": category,
            },
            ensure_ascii=False,
        )


class GeminiVlmProvider:
    """Google Gemini REST provider accepting native MP4 inlineData."""

    def __init__(self, api_key: str, model: str = "gemini-2.0-flash") -> None:
        if not api_key:
            raise ValueError("SURVEILLANCE_VLM_API_KEY manquante pour Gemini.")
        self.api_key = api_key
        self.model = model

    def analyze_clip(self, mp4_bytes: bytes, prompt: str, timeout_s: int) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        encoded = base64.b64encode(mp4_bytes).decode("ascii")
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inlineData": {"mimeType": "video/mp4", "data": encoded}},
                    ]
                }
            ],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
        }
        resp = httpx.post(
            url,
            params={"key": self.api_key},
            json=payload,
            timeout=float(timeout_s),
        )
        resp.raise_for_status()
        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            return ""
        parts = (candidates[0].get("content") or {}).get("parts") or []
        return "".join(str(p.get("text") or "") for p in parts)


class ClaudeVlmProvider:
    """Anthropic Claude adapter placeholder requiring frame extraction for raw MP4."""

    def __init__(self, api_key: str, model: str = "claude-3-5-sonnet-latest") -> None:
        if not api_key:
            raise ValueError("SURVEILLANCE_VLM_API_KEY manquante pour Claude.")
        self.api_key = api_key
        self.model = model

    def analyze_clip(self, mp4_bytes: bytes, prompt: str, timeout_s: int) -> str:
        _ = (mp4_bytes, prompt, timeout_s)
        raise NotImplementedError(
            "Le provider Claude nécessite l'extraction d'images clés (non configurée sur un MP4 brut)."
        )


def get_vlm_provider(provider_name: str | None = None) -> VlmProvider:
    name = (provider_name or settings.SURVEILLANCE_VLM_PROVIDER or "gemini").strip().lower()
    api_key = (settings.SURVEILLANCE_VLM_API_KEY or "").strip()
    if name == "mock":
        return MockVlmProvider()
    if name == "claude":
        return ClaudeVlmProvider(api_key=api_key, model=settings.SURVEILLANCE_VLM_MODEL)
    if name == "gemini":
        return GeminiVlmProvider(api_key=api_key, model=settings.SURVEILLANCE_VLM_MODEL)
    raise ValueError(f"Provider VLM inconnu : '{name}'")
