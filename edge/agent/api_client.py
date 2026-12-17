from typing import Any, Dict, List, Optional

import httpx


class TocManagerEdgeClient:
    """Outbound HTTPS client used by the local store mini-PC to talk to TocManager API."""

    def __init__(
        self,
        api_url: str,
        edge_token: str,
        timeout_s: float = 30.0,
        client: Optional[httpx.Client] = None,
    ) -> None:
        self.api_url = api_url.rstrip("/")
        self.edge_token = edge_token
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=timeout_s,
            headers={"X-Edge-Token": edge_token},
        )

    def _headers(self) -> Dict[str, str]:
        return {"X-Edge-Token": self.edge_token}

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def send_heartbeat(
        self,
        firmware_version: Optional[str] = None,
        camera_statuses: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        resp = self._client.post(
            f"{self.api_url}/surveillance/edge/heartbeat",
            headers=self._headers(),
            json={
                "firmware_version": firmware_version,
                "camera_statuses": camera_statuses or {},
            },
        )
        resp.raise_for_status()
        return resp.json()

    def list_cameras(self) -> List[Dict[str, Any]]:
        resp = self._client.get(
            f"{self.api_url}/surveillance/edge/cameras",
            headers=self._headers(),
        )
        resp.raise_for_status()
        return resp.json()

    def list_clip_requests(self) -> List[Dict[str, Any]]:
        resp = self._client.get(
            f"{self.api_url}/surveillance/edge/clip-requests",
            headers=self._headers(),
        )
        resp.raise_for_status()
        return resp.json()

    def upload_clip(
        self, request_id: str, mp4_bytes: bytes, filename: str = "clip.mp4"
    ) -> Dict[str, Any]:
        resp = self._client.post(
            f"{self.api_url}/surveillance/edge/clip-requests/{request_id}/upload",
            headers=self._headers(),
            files={"file": (filename, mp4_bytes, "video/mp4")},
        )
        resp.raise_for_status()
        return resp.json()

    def report_clip_failure(self, request_id: str, error_message: str) -> Dict[str, Any]:
        resp = self._client.post(
            f"{self.api_url}/surveillance/edge/clip-requests/{request_id}/fail",
            headers=self._headers(),
            json={"error_message": error_message[:1000]},
        )
        resp.raise_for_status()
        return resp.json()

    def ingest_event(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        resp = self._client.post(
            f"{self.api_url}/surveillance/edge/events",
            headers=self._headers(),
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()

    def upload_recording_segment(
        self,
        stream_key: str,
        mp4_bytes: bytes,
        started_at: str,
        ended_at: Optional[str] = None,
        duration_seconds: Optional[float] = None,
        recording_id: Optional[str] = None,
        finalize: bool = False,
        filename: str = "recording.mp4",
    ) -> Dict[str, Any]:
        data: Dict[str, str] = {
            "stream_key": stream_key,
            "started_at": started_at,
            "finalize": "true" if finalize else "false",
        }
        if ended_at is not None:
            data["ended_at"] = ended_at
        if duration_seconds is not None:
            data["duration_seconds"] = str(duration_seconds)
        if recording_id is not None:
            data["recording_id"] = recording_id
        resp = self._client.post(
            f"{self.api_url}/surveillance/edge/recordings/upload",
            headers=self._headers(),
            data=data,
            files={"file": (filename, mp4_bytes, "video/mp4")},
        )
        resp.raise_for_status()
        return resp.json()
