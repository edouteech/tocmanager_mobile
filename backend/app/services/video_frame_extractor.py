import logging
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import List, Optional, Sequence

logger = logging.getLogger(__name__)


def compute_frame_timestamps(
    alert_offset_seconds: Optional[float],
    frames_count: int = 3,
    step_seconds: float = 2.0,
    max_duration: Optional[float] = None,
) -> List[float]:
    """Compute bounded, deduplicated timestamps >= 0s around an alert offset."""
    count = max(1, min(5, int(frames_count or 3)))
    center = max(0.0, float(alert_offset_seconds or 0.0))
    step = max(0.5, float(step_seconds or 2.0))

    if count == 1:
        raw_points = [center]
    elif count == 2:
        raw_points = [center - step, center]
    else:
        half = count // 2
        raw_points = [center + (idx * step) for idx in range(-half, half + 1)]
        if len(raw_points) > count:
            raw_points = raw_points[:count]

    deduped: List[float] = []
    seen = set()
    for pt in raw_points:
        clamped = max(0.0, pt)
        if max_duration is not None and max_duration > 0:
            clamped = min(clamped, float(max_duration))
        rounded = round(clamped, 2)
        if rounded not in seen:
            seen.add(rounded)
            deduped.append(rounded)
    return deduped


def extract_frames_from_video_bytes(
    mp4_bytes: bytes,
    timestamps: Sequence[float],
    *,
    max_width: int = 640,
    timeout_s: int = 20,
) -> List[bytes]:
    """Extract resized JPEG keyframes around timestamps using ffmpeg."""
    if not mp4_bytes or not timestamps or not shutil.which("ffmpeg"):
        return []

    width = max(160, min(1920, int(max_width or 640)))
    frames: List[bytes] = []
    with tempfile.NamedTemporaryFile(suffix=".mp4") as tmp:
        tmp.write(mp4_bytes)
        tmp.flush()
        video_path = str(Path(tmp.name))
        for ts in timestamps:
            seek_s = max(0.0, float(ts))
            cmd = [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{seek_s:.2f}",
                "-i",
                video_path,
                "-frames:v",
                "1",
                "-vf",
                f"scale='min({width},iw)':-2",
                "-q:v",
                "5",
                "-f",
                "image2pipe",
                "-vcodec",
                "mjpeg",
                "pipe:1",
            ]
            try:
                proc = subprocess.run(cmd, capture_output=True, timeout=max(5, int(timeout_s)))
                if proc.returncode == 0 and proc.stdout:
                    frames.append(proc.stdout)
            except (subprocess.SubprocessError, OSError) as exc:
                logger.debug("ffmpeg frame extraction failed at %.2fs: %s", seek_s, exc)
    return frames
