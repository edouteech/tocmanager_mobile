import base64
import io
import json
from typing import Optional, Protocol, Sequence

import httpx
from PIL import Image

from app.core.config import settings
from app.services.video_frame_extractor import (
    compute_frame_timestamps,
    extract_frames_from_video_bytes,
)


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
        resp = httpx.post(url, params={"key": self.api_key}, json=payload, timeout=float(timeout_s))
        resp.raise_for_status()
        candidates = resp.json().get("candidates") or []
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


def _extract_default_frames(mp4_bytes: bytes) -> list[bytes]:
    ts_list = compute_frame_timestamps(0.0, frames_count=settings.SURVEILLANCE_VLM_FRAMES_COUNT)
    frames = extract_frames_from_video_bytes(
        mp4_bytes, ts_list, max_width=settings.SURVEILLANCE_VLM_FRAME_WIDTH
    )
    if not frames:
        raise RuntimeError("Aucune frame n'a pu être extraite pour le modèle VLM local.")
    return frames


def _resize_frame_for_vlm(raw_bytes: bytes, max_dim: int) -> bytes:
    """Downscale a JPEG/PNG frame so its longest edge is <= max_dim for faster CPU decoding."""
    if not raw_bytes or max_dim <= 0:
        return raw_bytes
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if max(img.width, img.height) <= max_dim:
                return raw_bytes
            rgb = img.convert("RGB")
            rgb.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=85)
            return buf.getvalue()
    except Exception:
        return raw_bytes


class OllamaVlmProvider:
    """Local CPU Ollama provider (/api/chat) consuming resized JPEG frames."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "qwen2.5vl:3b",
        client: Optional[httpx.Client] = None,
    ) -> None:
        self.base_url = (base_url or "http://localhost:11434").rstrip("/")
        self.model = model or "qwen2.5vl:3b"
        self._client = client

    def analyze_frames(self, frames: Sequence[bytes], prompt: str, timeout_s: int) -> str:
        max_dim = int(settings.SURVEILLANCE_VLM_MAX_IMAGE_DIM)
        num_predict = max(32, int(settings.SURVEILLANCE_VLM_NUM_PREDICT))
        images = [
            base64.b64encode(_resize_frame_for_vlm(f, max_dim)).decode("ascii")
            for f in frames
            if f
        ]
        if not images:
            return ""
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt, "images": images}],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1, "num_predict": num_predict},
        }
        if self._client is not None:
            resp = self._client.post(f"{self.base_url}/api/chat", json=payload, timeout=float(timeout_s))
        else:
            resp = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=float(timeout_s))
        resp.raise_for_status()
        msg = resp.json().get("message") or {}
        return str(msg.get("content") or "")

    def analyze_clip(self, mp4_bytes: bytes, prompt: str, timeout_s: int) -> str:
        return self.analyze_frames(_extract_default_frames(mp4_bytes), prompt, timeout_s)


class LocalOpenAiVlmProvider:
    """Local CPU llama.cpp / vLLM OpenAI-compatible multimodal provider (/v1/chat/completions)."""

    def __init__(
        self,
        base_url: str = "http://localhost:8080",
        model: str = "qwen2.5-vl-3b",
        api_key: str = "",
        client: Optional[httpx.Client] = None,
    ) -> None:
        self.base_url = (base_url or "http://localhost:8080").rstrip("/")
        self.model = model or "qwen2.5-vl-3b"
        self.api_key = api_key
        self._client = client

    def analyze_frames(self, frames: Sequence[bytes], prompt: str, timeout_s: int) -> str:
        valid = [f for f in frames if f]
        if not valid:
            return ""
        content = [{"type": "text", "text": prompt}]
        for frame in valid:
            b64 = base64.b64encode(frame).decode("ascii")
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": content}],
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        if self._client is not None:
            resp = self._client.post(
                f"{self.base_url}/v1/chat/completions", json=payload, headers=headers, timeout=float(timeout_s)
            )
        else:
            resp = httpx.post(
                f"{self.base_url}/v1/chat/completions", json=payload, headers=headers, timeout=float(timeout_s)
            )
        resp.raise_for_status()
        choices = resp.json().get("choices") or []
        if not choices:
            return ""
        return str(((choices[0].get("message") or {}).get("content")) or "")

    def analyze_clip(self, mp4_bytes: bytes, prompt: str, timeout_s: int) -> str:
        return self.analyze_frames(_extract_default_frames(mp4_bytes), prompt, timeout_s)


def get_vlm_provider(provider_name: str | None = None) -> VlmProvider:
    name = (provider_name or settings.SURVEILLANCE_VLM_PROVIDER or "gemini").strip().lower()
    api_key = (settings.SURVEILLANCE_VLM_API_KEY or "").strip()
    if name == "mock":
        return MockVlmProvider()
    if name in ("local_ollama", "ollama"):
        return OllamaVlmProvider(base_url=settings.SURVEILLANCE_VLM_BASE_URL, model=settings.SURVEILLANCE_VLM_MODEL)
    if name in ("local_openai", "llamacpp"):
        return LocalOpenAiVlmProvider(
            base_url=settings.SURVEILLANCE_VLM_BASE_URL,
            model=settings.SURVEILLANCE_VLM_MODEL,
            api_key=api_key,
        )
    if name == "claude":
        return ClaudeVlmProvider(api_key=api_key, model=settings.SURVEILLANCE_VLM_MODEL)
    if name == "gemini":
        return GeminiVlmProvider(api_key=api_key, model=settings.SURVEILLANCE_VLM_MODEL)
    raise ValueError(f"Provider VLM inconnu : '{name}'")
