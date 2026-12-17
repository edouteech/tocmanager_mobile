from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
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
