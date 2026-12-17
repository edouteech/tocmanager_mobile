from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
from typing import Dict, List, Optional

from edge.agent.api_client import TocManagerEdgeClient
from edge.agent.clip_extractor import has_mp4_signature

logger = logging.getLogger(__name__)


@dataclass
class _SegmentUploadState:
    recording_id: Optional[str] = None
    last_size: int = 0
    finalized: bool = False


def _utc_iso(ts: datetime) -> str:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class ContinuousRecordingManager:
    """Progressively upload continuous rolling MP4 segments per camera to TocManager."""

    def __init__(
        self,
        recordings_dir: Optional[Path] = None,
        segment_seconds: int = 300,
        keep_segments: int = 2,
    ) -> None:
        self.recordings_dir = recordings_dir
        self.segment_seconds = max(10, int(segment_seconds))
        self.keep_segments = max(1, int(keep_segments))
        self._states: Dict[str, _SegmentUploadState] = {}

    def _prune_finalized_segments(self, mp4_files: List[Path]) -> None:
        if len(mp4_files) <= 1:
            return
        completed = mp4_files[:-1]
        if len(completed) <= self.keep_segments:
            return
        for old_path in completed[: len(completed) - self.keep_segments]:
            state_key = str(old_path.resolve())
            state = self._states.get(state_key)
            if not state or not state.finalized:
                continue
            try:
                old_path.unlink(missing_ok=True)
                self._states.pop(state_key, None)
            except Exception as exc:
                logger.warning("Failed to prune old recording %s: %s", old_path, exc)

    def sync_file(
        self,
        api_client: TocManagerEdgeClient,
        stream_key: str,
        file_path: Path,
        started_at: datetime,
        *,
        ended_at: Optional[datetime] = None,
        duration_seconds: Optional[float] = None,
        finalize: bool = False,
    ) -> Optional[Dict]:
        if not file_path.is_file():
            return None
        raw_bytes = file_path.read_bytes()
        if not has_mp4_signature(raw_bytes):
            return None

        state_key = str(file_path.resolve())
        state = self._states.setdefault(state_key, _SegmentUploadState())
        if state.finalized and not finalize:
            return None
        if len(raw_bytes) == state.last_size and not (finalize and not state.finalized):
            return None

        res = api_client.upload_recording_segment(
            stream_key=stream_key,
            mp4_bytes=raw_bytes,
            started_at=_utc_iso(started_at),
            ended_at=_utc_iso(ended_at) if ended_at is not None else None,
            duration_seconds=duration_seconds,
            recording_id=state.recording_id,
            finalize=finalize,
            filename=file_path.name,
        )
        state.recording_id = res.get("id") or state.recording_id
        state.last_size = len(raw_bytes)
        state.finalized = bool(finalize)
        return res

    def sync_once(self, api_client: TocManagerEdgeClient) -> int:
        if not self.recordings_dir or not self.recordings_dir.is_dir():
            return 0
        uploaded = 0
        for cam_dir in sorted(self.recordings_dir.iterdir()):
            if not cam_dir.is_dir():
                continue
            stream_key = cam_dir.name.strip()
            if not stream_key:
                continue
            mp4_files = sorted(cam_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime)
            if not mp4_files:
                continue
            for idx, mp4_path in enumerate(mp4_files):
                is_latest = idx == len(mp4_files) - 1
                stat = mp4_path.stat()
                mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                started_at = mtime - timedelta(seconds=self.segment_seconds)
                try:
                    res = self.sync_file(
                        api_client,
                        stream_key,
                        mp4_path,
                        started_at,
                        ended_at=mtime if not is_latest else None,
                        duration_seconds=float(self.segment_seconds) if not is_latest else None,
                        finalize=not is_latest,
                    )
                    if res is not None:
                        uploaded += 1
                except Exception as exc:
                    logger.warning("Failed to sync recording %s: %s", mp4_path, exc)
            self._prune_finalized_segments(mp4_files)
        return uploaded
