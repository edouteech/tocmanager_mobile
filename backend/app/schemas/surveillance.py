from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

CameraLocation = Literal["caisse", "entree", "reserve", "rayon"]
ReviewStatusLiteral = Literal["confirmed", "false_positive"]


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class UtcSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    @field_serializer("*", when_used="json", check_fields=False)
    def serialize_datetimes(self, value: Any) -> Any:
        if isinstance(value, datetime):
            return _as_utc(value).isoformat().replace("+00:00", "Z")
        return value


class EdgeNodeCreate(BaseModel):
    magasin_id: Optional[str] = None
    name: str = Field(..., min_length=2, max_length=120)
    firmware_version: Optional[str] = Field(None, max_length=50)


class EdgeNodeUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    firmware_version: Optional[str] = Field(None, max_length=50)
    is_active: Optional[bool] = None


class EdgeNodeOut(UtcSchema):
    id: str
    boutique_id: str
    magasin_id: str
    magasin_name: Optional[str] = None
    name: str
    status: str
    last_heartbeat_at: Optional[datetime] = None
    firmware_version: Optional[str] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class EdgeNodeCreatedOut(EdgeNodeOut):
    plain_api_token: str


class CameraCreate(BaseModel):
    magasin_id: Optional[str] = None
    edge_node_id: Optional[str] = None
    name: str = Field(..., min_length=2, max_length=120)
    location: CameraLocation = "caisse"
    stream_key: Optional[str] = Field(None, max_length=120)
    zones_config: Dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True

    @field_validator("stream_key")
    @classmethod
    def clean_stream_key(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        stripped = v.strip()
        return stripped or None


class CameraUpdate(BaseModel):
    edge_node_id: Optional[str] = None
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    location: Optional[CameraLocation] = None
    stream_key: Optional[str] = Field(None, min_length=2, max_length=120)
    zones_config: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None
    status: Optional[Literal["online", "offline"]] = None


class CameraOut(UtcSchema):
    id: str
    boutique_id: str
    magasin_id: str
    magasin_name: Optional[str] = None
    edge_node_id: Optional[str] = None
    name: str
    location: str
    stream_key: str
    zones_config: Dict[str, Any]
    is_active: bool
    status: str
    created_at: datetime
    updated_at: datetime


class VideoEventOut(UtcSchema):
    id: str
    boutique_id: str
    magasin_id: str
    magasin_name: Optional[str] = None
    camera_id: Optional[str] = None
    camera_name: Optional[str] = None
    source: str
    event_type: str
    severity: str
    started_at: datetime
    ended_at: datetime
    vente_sync_id: Optional[str] = None
    cash_session_id: Optional[str] = None
    decaissement_sync_id: Optional[str] = None
    metadata_json: Dict[str, Any]
    clip_status: str
    recording_id: Optional[str] = None
    alert_timestamp: Optional[datetime] = None
    alert_offset_seconds: Optional[float] = None
    uniform_detected: Optional[bool] = None
    uniform_confidence: Optional[float] = None
    detected_employee_ids: Optional[List[str]] = None
    detected_employee_names: Optional[List[str]] = None
    ai_summary: Optional[str] = None
    ai_confidence: Optional[int] = None
    ai_category: Optional[str] = None
    review_status: str
    review_notes: Optional[str] = None
    reviewed_by_user_id: Optional[str] = None
    reviewed_by_name: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime


class ClipRequestOut(UtcSchema):
    id: str
    boutique_id: str
    magasin_id: str
    camera_id: str
    camera_name: Optional[str] = None
    stream_key: Optional[str] = None
    video_event_id: str
    window_start: datetime
    window_end: datetime
    status: str
    error_message: Optional[str] = None
    created_at: datetime


class VideoEventLookupRequest(BaseModel):
    vente_sync_ids: List[str] = Field(default_factory=list)
    cash_session_ids: List[str] = Field(default_factory=list)
    decaissement_sync_ids: List[str] = Field(default_factory=list)


class VideoEventReviewRequest(BaseModel):
    review_status: ReviewStatusLiteral
    review_notes: Optional[str] = Field(None, max_length=1000)


class ClipPlaybackTokenOut(BaseModel):
    token: str
    playback_url: str
    expires_in: int
    seek_offset_seconds: Optional[float] = None
    recording_id: Optional[str] = None
    playback_mode: str = "clip"


class EdgeHeartbeatRequest(BaseModel):
    firmware_version: Optional[str] = Field(None, max_length=50)
    camera_statuses: Dict[str, Literal["online", "offline"]] = Field(default_factory=dict)


class EdgeHeartbeatOut(UtcSchema):
    edge_node_id: str
    status: str
    last_heartbeat_at: datetime
    updated_cameras: int


class EdgeEventIngestRequest(BaseModel):
    stream_key: str = Field(..., min_length=1, max_length=120)
    event_type: str = Field("suspicious_gesture", min_length=2, max_length=50)
    severity: Literal["low", "medium", "high"] = "medium"
    started_at: datetime
    ended_at: datetime
    external_event_id: Optional[str] = Field(None, max_length=120)
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    request_clip: bool = True
    recording_id: Optional[str] = None
    alert_timestamp: Optional[datetime] = None
    alert_offset_seconds: Optional[float] = None


class EdgeEventIngestOut(UtcSchema):
    event: VideoEventOut
    clip_request_id: Optional[str] = None
    deduplicated: bool = False


class ClipRequestFailRequest(BaseModel):
    error_message: str = Field(..., min_length=1, max_length=1000)


class ClipPurgeRequest(BaseModel):
    retention_days: Optional[int] = Field(None, ge=1, le=3650)
    dry_run: bool = False


class ClipPurgeOut(UtcSchema):
    boutique_id: str
    retention_days: int
    cutoff_at: datetime
    dry_run: bool
    scanned: int
    expired_count: int
    files_deleted: int
    storage_errors: int
    recordings_expired: int = 0
    recording_files_deleted: int = 0
