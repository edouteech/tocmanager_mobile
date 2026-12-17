from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    JSON,
    String,
)

from app.core.database import Base
from app.models.common import generate_uuid, utc_now


class UniformReference(Base):
    """Store uniform reference image and shared-model embedding scoped per boutique."""

    __tablename__ = "uniform_references"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    boutique_id = Column(
        String(36), ForeignKey("boutiques.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label = Column(String(120), nullable=False, default="Uniforme")
    angle = Column(String(40), nullable=False, default="front")
    image_storage_key = Column(String(500), nullable=False)
    image_url = Column(String(500), nullable=False)
    embedding_json = Column(JSON, nullable=False, default=list)
    model_name = Column(String(80), nullable=False)
    created_by_user_id = Column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class EmployeeFaceReference(Base):
    """Employee facial vector embedding (no raw photo retained) scoped per boutique."""

    __tablename__ = "employee_face_references"
    __table_args__ = (
        Index("ix_emp_face_refs_btq_user", "boutique_id", "user_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    boutique_id = Column(
        String(36), ForeignKey("boutiques.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id = Column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    embedding_json = Column(JSON, nullable=False, default=list)
    model_name = Column(String(80), nullable=False)
    quality_score = Column(Float, nullable=False, default=1.0)
    consent_recorded_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    consent_recorded_by_user_id = Column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
