from dataclasses import dataclass
import os
from pathlib import Path
from typing import Tuple


def _parse_bool_env(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class EdgeAgentConfig:
    api_url: str
    edge_token: str
    frigate_url: str = "http://frigate:5000"
    rtsp_base_url: str = "rtsp://mediamtx:8554"
    sample_videos_dir: Path = Path("/sample_videos")
    mqtt_host: str = "mosquitto"
    mqtt_port: int = 1883
    poll_interval_seconds: float = 5.0
    heartbeat_interval_seconds: float = 30.0
    min_detection_score: float = 0.6
    allowed_labels: Tuple[str, ...] = ("person",)
    firmware_version: str = "toc-edge-1.0.0"
    clip_max_retries: int = 3
    event_cooldown_seconds: float = 30.0
    require_zones: bool = False
    mqtt_topic: str = "frigate/events"
    recording_mode: str = "clips"
    recording_segment_seconds: int = 300
    recordings_dir: Path = Path("/recordings")
    self_record_rtsp: bool = True
    recording_keep_segments: int = 2

    @classmethod
    def from_env(cls) -> "EdgeAgentConfig":
        raw_labels = os.getenv("EDGE_ALLOWED_LABELS", "person")
        labels = tuple(lbl.strip() for lbl in raw_labels.split(",") if lbl.strip()) or ("person",)
        raw_topic = os.getenv("EDGE_MQTT_TOPIC", "frigate/events").strip()
        raw_rec_mode = os.getenv("EDGE_RECORDING_MODE", "continuous").strip().lower()
        rec_mode = raw_rec_mode if raw_rec_mode in ("continuous", "clips") else "continuous"
        return cls(
            api_url=os.getenv("TOCMANAGER_API_URL", "http://host.docker.internal:8000/api/v1").rstrip("/"),
            edge_token=os.getenv("EDGE_NODE_TOKEN", "").strip(),
            frigate_url=os.getenv("FRIGATE_URL", "http://frigate:5000").rstrip("/"),
            rtsp_base_url=os.getenv("MEDIAMTX_RTSP_BASE", "rtsp://mediamtx:8554").rstrip("/"),
            sample_videos_dir=Path(os.getenv("SAMPLE_VIDEOS_DIR", "/sample_videos")),
            mqtt_host=os.getenv("MQTT_HOST", "mosquitto"),
            mqtt_port=int(os.getenv("MQTT_PORT", "1883")),
            poll_interval_seconds=float(os.getenv("EDGE_POLL_INTERVAL_SECONDS", "5")),
            heartbeat_interval_seconds=float(os.getenv("EDGE_HEARTBEAT_INTERVAL_SECONDS", "30")),
            min_detection_score=float(os.getenv("EDGE_MIN_DETECTION_SCORE", "0.6")),
            allowed_labels=labels,
            firmware_version=os.getenv("EDGE_FIRMWARE_VERSION", "toc-edge-1.0.0"),
            clip_max_retries=max(1, int(os.getenv("EDGE_CLIP_MAX_RETRIES", "3"))),
            event_cooldown_seconds=max(0.0, float(os.getenv("EDGE_EVENT_COOLDOWN_SECONDS", "30"))),
            require_zones=_parse_bool_env("EDGE_REQUIRE_ZONES", default=False),
            mqtt_topic=raw_topic or "frigate/events",
            recording_mode=rec_mode,
            recording_segment_seconds=max(10, int(os.getenv("EDGE_RECORDING_SEGMENT_SECONDS", "300"))),
            recordings_dir=Path(os.getenv("RECORDINGS_DIR", "/recordings")),
            self_record_rtsp=_parse_bool_env("EDGE_SELF_RECORD_RTSP", default=True),
            recording_keep_segments=max(1, int(os.getenv("EDGE_RECORDING_KEEP_SEGMENTS", "2"))),
        )
