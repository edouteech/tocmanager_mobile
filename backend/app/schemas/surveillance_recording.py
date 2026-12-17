from datetime import datetime
from typing import Optional

from app.schemas.surveillance import UtcSchema


class VideoRecordingOut(UtcSchema):
    id: str
    boutique_id: str
    magasin_id: str
    camera_id: str
    camera_name: Optional[str] = None
    stream_key: Optional[str] = None
    started_at: datetime
    ended_at: Optional[datetime] = None
    duration_seconds: Optional[float] = None
    file_size_bytes: int = 0
    status: str
    created_at: datetime
    updated_at: datetime
