from datetime import datetime, timezone
import json
import logging
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


def _to_iso_utc(epoch_value: Any, fallback: datetime) -> str:
    if isinstance(epoch_value, (int, float)) and epoch_value > 0:
        dt = datetime.fromtimestamp(float(epoch_value), tz=timezone.utc)
        return dt.isoformat().replace("+00:00", "Z")
    return fallback.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _classify_zone_event(zones: List[str], score: float) -> Tuple[str, str]:
    """Map Frigate zone names and confidence score to TocManager event_type and severity."""
    lowered = [z.lower() for z in zones]
    if any("caisse" in z for z in lowered):
        return "drawer_open", "high"
    if any("reserve" in z or "stock" in z for z in lowered):
        return "intrusion", "high"
    return "suspicious_gesture", "high" if score >= 0.85 else "medium"


def translate_frigate_mqtt_event(
    raw_payload: str | bytes,
    allowed_labels: Tuple[str, ...] = ("person",),
    min_score: float = 0.6,
    require_zones: bool = False,
    request_clip: bool = True,
) -> Optional[Dict[str, Any]]:
    """Convert a Frigate MQTT `frigate/events` payload into an EdgeEventIngestRequest dict."""
    try:
        text = raw_payload.decode("utf-8") if isinstance(raw_payload, (bytes, bytearray)) else raw_payload
        parsed = json.loads(text)
    except (ValueError, TypeError, UnicodeDecodeError):
        return None

    if not isinstance(parsed, dict):
        return None

    msg_type = str(parsed.get("type") or "").lower()
    if msg_type not in ("new", "end"):
        return None

    after = parsed.get("after")
    if not isinstance(after, dict):
        return None

    label = str(after.get("label") or "").strip().lower()
    if label not in {item.lower() for item in allowed_labels}:
        return None

    score = float(after.get("top_score") or after.get("score") or 0.0)
    if score < min_score:
        return None

    stream_key = str(after.get("camera") or "").strip()
    if not stream_key:
        return None

    zones = [
        str(z).strip()
        for z in (after.get("entered_zones") or after.get("current_zones") or [])
        if str(z).strip()
    ]
    if require_zones and not zones:
        return None

    now = datetime.now(timezone.utc)
    started_at = _to_iso_utc(after.get("start_time"), now)
    ended_at = _to_iso_utc(after.get("end_time"), now)

    event_type, severity = _classify_zone_event(zones, score)
    event_id = str(after.get("id") or "").strip() or None

    return {
        "stream_key": stream_key,
        "event_type": event_type,
        "severity": severity,
        "started_at": started_at,
        "ended_at": ended_at,
        "alert_timestamp": started_at,
        "external_event_id": event_id,
        "request_clip": bool(request_clip),
        "metadata_json": {
            "frigate_label": label,
            "frigate_score": round(score, 3),
            "frigate_zones": zones,
            "frigate_msg_type": msg_type,
        },
    }


class FrigateMqttListener:
    """Optional MQTT subscriber pushing qualifying Frigate detections to TocManager."""

    def __init__(
        self,
        host: str,
        port: int,
        on_event: Callable[[Dict[str, Any]], None],
        allowed_labels: Tuple[str, ...] = ("person",),
        min_score: float = 0.6,
        cooldown_seconds: float = 0.0,
        require_zones: bool = False,
        topic: str = "frigate/events",
        request_clip: bool = True,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.host = host
        self.port = port
        self.on_event = on_event
        self.allowed_labels = allowed_labels
        self.min_score = min_score
        self.cooldown_seconds = max(0.0, float(cooldown_seconds))
        self.require_zones = bool(require_zones)
        self.request_clip = bool(request_clip)
        self.topic = (topic or "frigate/events").strip() or "frigate/events"
        self._clock = clock
        self._last_forwarded_at: Dict[str, float] = {}
        self._client = None

    def handle_raw_payload(self, raw_payload: str | bytes) -> bool:
        """Translate a Frigate MQTT payload, apply per-camera cooldown, and forward it."""
        translated = translate_frigate_mqtt_event(
            raw_payload,
            allowed_labels=self.allowed_labels,
            min_score=self.min_score,
            require_zones=self.require_zones,
            request_clip=self.request_clip,
        )
        if not translated:
            return False

        stream_key = translated["stream_key"]
        now = self._clock()
        if self.cooldown_seconds > 0:
            last = self._last_forwarded_at.get(stream_key)
            if last is not None and (now - last) < self.cooldown_seconds:
                return False

        self._last_forwarded_at[stream_key] = now
        try:
            self.on_event(translated)
            return True
        except Exception as exc:
            logger.warning("Failed to forward Frigate MQTT event: %s", exc)
            return False

    def start(self) -> None:
        import paho.mqtt.client as mqtt

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

        def handle_connect(cli, _userdata, _flags, _reason_code, _properties=None):
            cli.subscribe(self.topic)

        def handle_message(_cli, _userdata, msg):
            self.handle_raw_payload(msg.payload)

        client.on_connect = handle_connect
        client.on_message = handle_message
        client.connect_async(self.host, self.port, keepalive=60)
        client.loop_start()
        self._client = client

    def stop(self) -> None:
        if self._client is not None:
            self._client.loop_stop()
            self._client.disconnect()
            self._client = None
