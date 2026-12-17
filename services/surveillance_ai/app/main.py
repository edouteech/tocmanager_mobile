from typing import List, Optional

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

from app.config import AiServiceConfig, load_config
from app.face_engine import InsightFaceEngine
from app.image_utils import InvalidImageError, decode_base64_image
from app.uniform_engine import UniformEngine


class ImageEmbedRequest(BaseModel):
    image_base64: str = Field(..., min_length=1)


class FaceItem(BaseModel):
    bbox: List[int]
    embedding: List[float]
    quality_score: float


class FacesEmbedResponse(BaseModel):
    faces: List[FaceItem]
    model_name: str


class UniformEmbedResponse(BaseModel):
    embedding: List[float]
    model_name: str


class HealthResponse(BaseModel):
    status: str
    face_model: str
    uniform_model: str
    face_engine_loaded: bool
    uniform_engine_mode: str


def create_app(
    face_engine: Optional[InsightFaceEngine] = None,
    uniform_engine: Optional[UniformEngine] = None,
    config: Optional[AiServiceConfig] = None,
) -> FastAPI:
    cfg = config or load_config()
    active_face = face_engine or InsightFaceEngine(
        model_pack=cfg.face_model_pack,
        det_size=cfg.face_det_size,
        models_dir=cfg.insightface_home,
    )
    active_uniform = uniform_engine or UniformEngine(onnx_model_path=cfg.uniform_onnx_model_path)

    api = FastAPI(title="TocManager Surveillance AI", version="1.0.0")

    @api.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            face_model=active_face.model_name,
            uniform_model=active_uniform.model_name,
            face_engine_loaded=active_face.is_loaded,
            uniform_engine_mode=active_uniform.mode,
        )

    @api.post("/faces/embed", response_model=FacesEmbedResponse)
    def embed_faces(payload: ImageEmbedRequest) -> FacesEmbedResponse:
        try:
            image_bytes = decode_base64_image(payload.image_base64, max_bytes=cfg.max_image_bytes)
        except InvalidImageError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        faces = active_face.embed_faces(image_bytes)
        return FacesEmbedResponse(
            faces=[FaceItem(**item) for item in faces],
            model_name=active_face.model_name,
        )

    @api.post("/uniforms/embed", response_model=UniformEmbedResponse)
    def embed_uniform(payload: ImageEmbedRequest) -> UniformEmbedResponse:
        try:
            image_bytes = decode_base64_image(payload.image_base64, max_bytes=cfg.max_image_bytes)
        except InvalidImageError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        embedding, model_name = active_uniform.embed_uniform(image_bytes)
        return UniformEmbedResponse(embedding=embedding, model_name=model_name)

    return api


app = create_app()
