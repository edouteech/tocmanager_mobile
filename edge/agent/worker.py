import logging
import time
from typing import Optional

from edge.agent.api_client import TocManagerEdgeClient
from edge.agent.clip_extractor import ClipExtractor
from edge.agent.config import EdgeAgentConfig
from edge.agent.frigate_bridge import FrigateMqttListener

logger = logging.getLogger(__name__)


class EdgeAgentWorker:
    """Poll TocManager clip requests, send heartbeats and forward Frigate MQTT events."""

    def __init__(
        self,
        config: EdgeAgentConfig,
        api_client: Optional[TocManagerEdgeClient] = None,
        clip_extractor: Optional[ClipExtractor] = None,
    ) -> None:
        self.config = config
        self.api_client = api_client or TocManagerEdgeClient(
            api_url=config.api_url,
            edge_token=config.edge_token,
        )
        self.clip_extractor = clip_extractor or ClipExtractor(
            frigate_url=config.frigate_url,
            rtsp_base_url=config.rtsp_base_url,
            sample_videos_dir=config.sample_videos_dir,
        )

    def run_heartbeat_once(self) -> int:
        cameras = self.api_client.list_cameras()
        statuses = {
            cam["stream_key"]: "online"
            for cam in cameras
            if cam.get("stream_key")
        }
        res = self.api_client.send_heartbeat(
            firmware_version=self.config.firmware_version,
            camera_statuses=statuses,
        )
        return int(res.get("updated_cameras", 0))

    def process_pending_clips_once(self) -> int:
        requests = self.api_client.list_clip_requests()
        processed = 0
        for req in requests:
            req_id = req["id"]
            stream_key = req.get("stream_key") or ""
            try:
                mp4_bytes = self.clip_extractor.extract_clip(
                    stream_key=stream_key,
                    window_start=req["window_start"],
                    window_end=req["window_end"],
                )
                self.api_client.upload_clip(req_id, mp4_bytes, filename=f"{stream_key or req_id}.mp4")
                processed += 1
            except Exception as exc:
                logger.warning("Clip extraction/upload failed for request=%s: %s", req_id, exc)
                try:
                    self.api_client.report_clip_failure(req_id, str(exc))
                except Exception as report_exc:
                    logger.warning("Could not report clip failure for %s: %s", req_id, report_exc)
        return processed

    def run_forever(self) -> None:
        mqtt_listener = FrigateMqttListener(
            host=self.config.mqtt_host,
            port=self.config.mqtt_port,
            on_event=self.api_client.ingest_event,
            allowed_labels=self.config.allowed_labels,
            min_score=self.config.min_detection_score,
        )
        mqtt_listener.start()
        last_heartbeat = 0.0
        try:
            while True:
                now = time.monotonic()
                if now - last_heartbeat >= self.config.heartbeat_interval_seconds:
                    try:
                        self.run_heartbeat_once()
                    except Exception as exc:
                        logger.warning("Heartbeat failed: %s", exc)
                    last_heartbeat = now
                try:
                    self.process_pending_clips_once()
                except Exception as exc:
                    logger.warning("Clip poll loop error: %s", exc)
                time.sleep(self.config.poll_interval_seconds)
        finally:
            mqtt_listener.stop()
            self.api_client.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = EdgeAgentConfig.from_env()
    if not cfg.edge_token or cfg.edge_token.startswith("replace-with"):
        raise SystemExit("EDGE_NODE_TOKEN manquant : configurez un token EdgeNode valide dans edge/.env.")
    EdgeAgentWorker(cfg).run_forever()


if __name__ == "__main__":
    main()
