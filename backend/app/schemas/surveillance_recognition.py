from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel

from app.schemas.surveillance import UtcSchema

UniformAngle = Literal["front", "back", "side_left", "side_right", "other"]


class UniformReferenceOut(UtcSchema):
    id: str
    boutique_id: str
    label: str
    angle: str
    image_url: str
    model_name: str
    created_at: datetime


class UniformMatchResultOut(BaseModel):
    detected: Optional[bool] = None
    confidence: Optional[float] = None
    matched_reference_id: Optional[str] = None
    matched_label: Optional[str] = None
    skipped_no_refs: bool = False
    model_name: Optional[str] = None
