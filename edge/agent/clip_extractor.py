from datetime import datetime, timezone
import logging
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


def has_mp4_signature(raw_bytes: bytes) -> bool:
    return bool(raw_bytes) and len(raw_bytes) >= 12 and b"ftyp" in raw_bytes[:64]


def _parse_epoch_seconds(iso_timestamp: str) -> int:
    normalized = iso_timestamp.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


class ClipExtractor:
    """Extract a short MP4 clip using Frigate HTTP API, RTSP FFmpeg, or local sample MP4 fallback."""

    def __init__(
        self,
        frigate_url: str = "",
        rtsp_base_url: str = "",
        sample_videos_dir: Optional[Path] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.frigate_url = frigate_url.rstrip("/")
        self.rtsp_base_url = rtsp_base_url.rstrip("/")
        self.sample_videos_dir = sample_videos_dir
        self._owns_client = http_client is None
        self._http_client = http_client or httpx.Client(timeout=25.0)

    def extract_clip(self, stream_key: str, window_start: str, window_end: str) -> bytes:
        frigate_bytes = self._try_frigate(stream_key, window_start, window_end)
        if frigate_bytes:
            return frigate_bytes

        rtsp_bytes = self._try_rtsp_ffmpeg(stream_key, window_start, window_end)
        if rtsp_bytes:
            return rtsp_bytes

        sample_bytes = self._try_sample_fallback(stream_key)
        if sample_bytes:
            return sample_bytes

        raise RuntimeError(f"Aucune source MP4 disponible pour extraire le clip '{stream_key}'.")

    def _try_frigate(self, stream_key: str, window_start: str, window_end: str) -> Optional[bytes]:
        if not self.frigate_url:
            return None
        try:
            start_ts = _parse_epoch_seconds(window_start)
            end_ts = max(start_ts + 5, _parse_epoch_seconds(window_end))
            url = f"{self.frigate_url}/api/{stream_key}/start/{start_ts}/end/{end_ts}/clip.mp4"
            resp = self._http_client.get(url)
            if resp.status_code == 200 and has_mp4_signature(resp.content):
                return resp.content
        except Exception as exc:
            logger.debug("Frigate clip fetch skipped for %s: %s", stream_key, exc)
        return None

    def _try_rtsp_ffmpeg(self, stream_key: str, window_start: str, window_end: str) -> Optional[bytes]:
        if not self.rtsp_base_url or not shutil.which("ffmpeg"):
            return None
        try:
            start_ts = _parse_epoch_seconds(window_start)
            end_ts = max(start_ts + 5, _parse_epoch_seconds(window_end))
            duration = min(45, max(5, end_ts - start_ts))
            rtsp_url = f"{self.rtsp_base_url}/{stream_key}"
            with tempfile.NamedTemporaryFile(suffix=".mp4") as tmp:
                cmd = [
                    "ffmpeg",
                    "-y",
                    "-rtsp_transport",
                    "tcp",
                    "-i",
                    rtsp_url,
                    "-t",
                    str(duration),
                    "-c",
                    "copy",
                    "-movflags",
                    "+faststart",
                    tmp.name,
                ]
                proc = subprocess.run(cmd, capture_output=True, timeout=duration + 15)
                if proc.returncode == 0:
                    data = Path(tmp.name).read_bytes()
                    if has_mp4_signature(data):
                        return data
        except Exception as exc:
            logger.debug("FFmpeg RTSP capture failed for %s: %s", stream_key, exc)
        return None

    def _try_sample_fallback(self, stream_key: str) -> Optional[bytes]:
        if not self.sample_videos_dir or not self.sample_videos_dir.is_dir():
            return None
        direct = self.sample_videos_dir / f"{stream_key}.mp4"
        candidates = [direct] if direct.is_file() else sorted(self.sample_videos_dir.glob("*.mp4"))
        for path in candidates:
            try:
                raw = path.read_bytes()
                if has_mp4_signature(raw):
                    return raw
            except OSError:
                continue
        return None
