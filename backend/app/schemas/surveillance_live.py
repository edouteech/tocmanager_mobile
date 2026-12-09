from typing import Optional

from pydantic import BaseModel


class LiveStreamTokenOut(BaseModel):
    token: str
    stream_key: str
    webrtc_url: Optional[str] = None
    hls_url: Optional[str] = None
    expires_in: int
    live_configured: bool


class MediaMtxAuthRequest(BaseModel):
    ip: Optional[str] = None
    user: Optional[str] = None
    password: Optional[str] = None
    token: Optional[str] = None
    path: str = ""
    protocol: Optional[str] = None
    id: Optional[str] = None
    action: str
    query: Optional[str] = None
