from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.common import generate_uuid, utc_now


class EdgeNode(Base):
    """Local store mini-PC / gateway pushing video clips and heartbeats to TocManager."""

    __tablename__ = "edge_nodes"
    __table_args__ = (
        Index("ix_edge_nodes_boutique_magasin", "boutique_id", "magasin_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    boutique_id = Column(
        String(36), ForeignKey("boutiques.id", ondelete="CASCADE"), nullable=False, index=True
    )
    magasin_id = Column(
        String(36), ForeignKey("magasins.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = Column(String(120), nullable=False)
    api_token_hash = Column(String(128), unique=True, nullable=False, index=True)
    status = Column(String(20), nullable=False, default="offline")
    last_heartbeat_at = Column(DateTime(timezone=True), nullable=True)
    firmware_version = Column(String(50), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    cameras = relationship("Camera", back_populates="edge_node")


class Camera(Base):
    """IP surveillance camera linked to a magasin and optionally an EdgeNode."""

    __tablename__ = "cameras"
    __table_args__ = (
        UniqueConstraint("boutique_id", "stream_key", name="uq_cameras_boutique_stream_key"),
        Index("ix_cameras_boutique_magasin_loc", "boutique_id", "magasin_id", "location"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    boutique_id = Column(
        String(36), ForeignKey("boutiques.id", ondelete="CASCADE"), nullable=False, index=True
    )
    magasin_id = Column(
        String(36), ForeignKey("magasins.id", ondelete="CASCADE"), nullable=False, index=True
    )
    edge_node_id = Column(
        String(36), ForeignKey("edge_nodes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name = Column(String(120), nullable=False)
    location = Column(String(30), nullable=False, default="caisse")
    stream_key = Column(String(120), nullable=False)
    zones_config = Column(JSON, nullable=False, default=dict)
    is_active = Column(Boolean, nullable=False, default=True)
    status = Column(String(20), nullable=False, default="offline")
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    edge_node = relationship("EdgeNode", back_populates="cameras")
    video_events = relationship("VideoEvent", back_populates="camera")
    video_recordings = relationship("VideoRecording", back_populates="camera")


class VideoEvent(Base):
    """Surveillance incident correlated with POS operations or edge detection."""

    __tablename__ = "video_events"
    __table_args__ = (
        Index("ix_video_events_btq_mag_started", "boutique_id", "magasin_id", "started_at"),
        Index("ix_video_events_btq_review", "boutique_id", "review_status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    boutique_id = Column(
        String(36), ForeignKey("boutiques.id", ondelete="CASCADE"), nullable=False, index=True
    )
    magasin_id = Column(
        String(36), ForeignKey("magasins.id", ondelete="CASCADE"), nullable=False, index=True
    )
    camera_id = Column(
        String(36), ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source = Column(String(30), nullable=False, default="pos_correlation")
    event_type = Column(String(50), nullable=False, index=True)
    severity = Column(String(20), nullable=False, default="medium")
    started_at = Column(DateTime(timezone=True), nullable=False)
    ended_at = Column(DateTime(timezone=True), nullable=False)
    vente_sync_id = Column(
        String(36), ForeignKey("ventes.sync_id", ondelete="SET NULL"), nullable=True, index=True
    )
    cash_session_id = Column(
        String(36),
        ForeignKey("cash_register_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    decaissement_sync_id = Column(
        String(36),
        ForeignKey("decaissements.sync_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    metadata_json = Column(JSON, nullable=False, default=dict)
    clip_status = Column(String(20), nullable=False, default="requested")
    clip_storage_key = Column(String(500), nullable=True)
    recording_id = Column(String(36), nullable=True, index=True)
    alert_timestamp = Column(DateTime(timezone=True), nullable=True)
    alert_offset_seconds = Column(Float, nullable=True)
    uniform_detected = Column(Boolean, nullable=True)
    uniform_confidence = Column(Float, nullable=True)
    detected_employee_ids = Column(JSON, nullable=True)
    detected_employee_names = Column(JSON, nullable=True)
    ai_summary = Column(Text, nullable=True)
    ai_confidence = Column(Integer, nullable=True)
    ai_category = Column(String(50), nullable=True)
    review_status = Column(String(20), nullable=False, default="pending")
    review_notes = Column(Text, nullable=True)
    reviewed_by_user_id = Column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_by_name = Column(String(255), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    camera = relationship("Camera", back_populates="video_events")
    recording = relationship(
        "VideoRecording",
        primaryjoin="VideoEvent.recording_id == VideoRecording.id",
        foreign_keys="[VideoEvent.recording_id]",
        back_populates="video_events",
    )
    clip_requests = relationship(
        "ClipRequest", back_populates="video_event", cascade="all, delete-orphan"
    )


class ClipRequest(Base):
    """Pending clip extraction task pulled by a local store EdgeNode."""

    __tablename__ = "clip_requests"
    __table_args__ = (
        Index("ix_clip_requests_btq_mag_status", "boutique_id", "magasin_id", "status"),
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
    video_event_id = Column(
        String(36), ForeignKey("video_events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    window_start = Column(DateTime(timezone=True), nullable=False)
    window_end = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    video_event = relationship("VideoEvent", back_populates="clip_requests")
