import logging
from pathlib import Path
import subprocess
from typing import Any, Callable, Dict, List, Optional, Sequence

logger = logging.getLogger(__name__)


def _terminate_process(proc: Any, stream_key: str) -> None:
    try:
        if proc.poll() is not None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except Exception:
            proc.kill()
    except Exception as exc:
        logger.warning("Failed to stop ffmpeg for camera %s: %s", stream_key, exc)


class RtspSegmentRecorder:
    """Supervise one `ffmpeg -f segment` process per active RTSP camera."""

    def __init__(
        self,
        rtsp_base_url: str,
        recordings_dir: Path,
        segment_seconds: int = 300,
        popen_fn: Optional[Callable[..., Any]] = None,
    ) -> None:
        self.rtsp_base_url = rtsp_base_url.rstrip("/")
        self.recordings_dir = Path(recordings_dir)
        self.segment_seconds = max(10, int(segment_seconds))
        self._popen = popen_fn or subprocess.Popen
        self._processes: Dict[str, Any] = {}

    def build_command(self, stream_key: str) -> List[str]:
        cam_dir = self.recordings_dir / stream_key
        pattern = str(cam_dir / "seg_%Y%m%dT%H%M%SZ.mp4")
        return [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-rtsp_transport",
            "tcp",
            "-i",
            f"{self.rtsp_base_url}/{stream_key}",
            "-c",
            "copy",
            "-an",
            "-f",
            "segment",
            "-segment_time",
            str(self.segment_seconds),
            "-segment_format",
            "mp4",
            "-segment_format_options",
            "movflags=frag_keyframe+empty_moov+default_base_moof",
            "-reset_timestamps",
            "1",
            "-strftime",
            "1",
            pattern,
        ]

    def reconcile(self, active_stream_keys: Sequence[str]) -> int:
        desired: List[str] = []
        seen = set()
        for raw in active_stream_keys:
            key = (raw or "").strip()
            if key and "/" not in key and "\\" not in key and key not in seen:
                seen.add(key)
                desired.append(key)

        for existing in list(self._processes.keys()):
            if existing not in seen:
                proc = self._processes.pop(existing)
                _terminate_process(proc, existing)

        started = 0
        for key in desired:
            proc = self._processes.get(key)
            if proc is not None and proc.poll() is None:
                continue
            if proc is not None:
                logger.warning("Restarting stopped ffmpeg segment recorder for camera=%s", key)
            (self.recordings_dir / key).mkdir(parents=True, exist_ok=True)
            cmd = self.build_command(key)
            try:
                self._processes[key] = self._popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                started += 1
            except Exception as exc:
                logger.warning("Failed to start ffmpeg recorder for camera=%s: %s", key, exc)
        return started

    def stop_all(self) -> None:
        for key, proc in list(self._processes.items()):
            _terminate_process(proc, key)
        self._processes.clear()
