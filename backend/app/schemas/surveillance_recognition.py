from datetime import datetime
from typing import List, Literal, Optional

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


class FaceConfigOut(BaseModel):
    enabled: bool
    provider: str
    threshold: float


class FaceConfigUpdate(BaseModel):
    enabled: bool


class EmployeeFaceRefOut(UtcSchema):
    id: str
    boutique_id: str
    user_id: str
    employee_name: Optional[str] = None
    model_name: str
    quality_score: float
    consent_recorded_at: datetime
    created_at: datetime


class RecognizedEmployeeOut(BaseModel):
    user_id: str
    name: str
    confidence: float


class FaceMatchSummaryOut(BaseModel):
    enabled: bool
    total_faces_detected: int = 0
    recognized_employees: List[RecognizedEmployeeOut] = []
    unknown_faces_count: int = 0

