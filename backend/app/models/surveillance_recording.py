from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.common import generate_uuid, utc_now


class VideoRecording(Base):
    """Continuous main camera recording segment indexed by alert timestamps."""

    __tablename__ = "video_recordings"
    __table_args__ = (
        Index("ix_video_recordings_cam_started", "boutique_id", "camera_id", "started_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    boutique_id = Column(
        String(36), ForeignKey("boutiques.id", ondelete="CASCADE"), nullable=False, index=True
    )
    magasin_id = Column(
        String(36), ForeignKey("magasins.id", ondelete="CASCADE"), nullable=False, index=True
    )
    camera_id = Column(
        String(36), ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    storage_key = Column(String(500), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=False)
    ended_at = Column(DateTime(timezone=True), nullable=True)
    duration_seconds = Column(Float, nullable=True)
    file_size_bytes = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False, default="recording")
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    camera = relationship("Camera", back_populates="video_recordings")
    video_events = relationship(
        "VideoEvent",
        primaryjoin="VideoRecording.id == VideoEvent.recording_id",
        foreign_keys="[VideoEvent.recording_id]",
        back_populates="recording",
    )
