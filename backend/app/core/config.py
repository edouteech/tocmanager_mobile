import json
import os
from typing import Any, List, Optional, Union
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DEV_SECRET_KEY = "dev-only-insecure-secret-key-not-for-prod"
MIN_PROD_SECRET_LENGTH = 32


class Settings(BaseSettings):
    PROJECT_NAME: str = "TocManager API"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    ENABLE_DEMO_SEED: bool = True

    SECRET_KEY: str = os.getenv("SECRET_KEY", DEFAULT_DEV_SECRET_KEY)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 48  # 48 hours
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 30  # 30 days (sliding rotation)

    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./tocmanager.db")

    BACKEND_CORS_ORIGINS: Union[List[str], str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
    ]

    BOOTSTRAP_SUPERADMIN_USERNAME: str = "admin"
    BOOTSTRAP_SUPERADMIN_EMAIL: Optional[str] = None
    BOOTSTRAP_SUPERADMIN_PASSWORD: Optional[str] = None

    FEEXPAY_BASE_URL: str = os.getenv("FEEXPAY_BASE_URL", "https://api-v2.feexpay.me")
    FEEXPAY_MODE: str = os.getenv("FEEXPAY_MODE", "sandbox")
    FEEXPAY_API_KEY: Optional[str] = os.getenv("FEEXPAY_API_KEY")
    FEEXPAY_API_ID: Optional[str] = os.getenv("FEEXPAY_API_ID")
    FEEXPAY_LIVE_API_KEY: Optional[str] = os.getenv("FEEXPAY_LIVE_API_KEY")
    FEEXPAY_LIVE_API_ID: Optional[str] = os.getenv("FEEXPAY_LIVE_API_ID")
    PAYMENT_ENCRYPTION_KEY: Optional[str] = os.getenv("PAYMENT_ENCRYPTION_KEY")

    # Object storage (Cloudflare R2 / S3-compatible, local dev fallback)
    S3_ENDPOINT_URL: Optional[str] = os.getenv("S3_ENDPOINT_URL")
    S3_REGION: str = os.getenv("S3_REGION", "auto")
    S3_BUCKET: Optional[str] = os.getenv("S3_BUCKET")
    S3_ACCESS_KEY_ID: Optional[str] = os.getenv("S3_ACCESS_KEY_ID")
    S3_SECRET_ACCESS_KEY: Optional[str] = os.getenv("S3_SECRET_ACCESS_KEY")
    S3_PUBLIC_BASE_URL: Optional[str] = os.getenv("S3_PUBLIC_BASE_URL")
    LOCAL_UPLOAD_DIR: str = os.getenv("LOCAL_UPLOAD_DIR", "./uploads")

    # Surveillance video clips & continuous recordings
    SURVEILLANCE_CLIP_MAX_MB: int = int(os.getenv("SURVEILLANCE_CLIP_MAX_MB", "50"))
    SURVEILLANCE_RECORDING_MAX_MB: int = int(os.getenv("SURVEILLANCE_RECORDING_MAX_MB", "500"))
    SURVEILLANCE_CLIP_TOKEN_TTL_SECONDS: int = int(os.getenv("SURVEILLANCE_CLIP_TOKEN_TTL_SECONDS", "300"))
    SURVEILLANCE_CLIP_RETENTION_DAYS: int = int(os.getenv("SURVEILLANCE_CLIP_RETENTION_DAYS", "30"))
    SURVEILLANCE_VLM_ENABLED: bool = os.getenv("SURVEILLANCE_VLM_ENABLED", "false").lower() in ("1", "true", "yes")
    SURVEILLANCE_VLM_PROVIDER: str = os.getenv("SURVEILLANCE_VLM_PROVIDER", "gemini")
    SURVEILLANCE_VLM_MODEL: str = os.getenv("SURVEILLANCE_VLM_MODEL", "gemini-2.0-flash")
    SURVEILLANCE_VLM_API_KEY: Optional[str] = os.getenv("SURVEILLANCE_VLM_API_KEY")
    SURVEILLANCE_VLM_BASE_URL: str = os.getenv("SURVEILLANCE_VLM_BASE_URL", "http://localhost:11434")
    SURVEILLANCE_VLM_FRAMES_COUNT: int = int(os.getenv("SURVEILLANCE_VLM_FRAMES_COUNT", "3"))
    SURVEILLANCE_VLM_FRAME_WIDTH: int = int(os.getenv("SURVEILLANCE_VLM_FRAME_WIDTH", "640"))
    SURVEILLANCE_VLM_CONCURRENCY: int = int(os.getenv("SURVEILLANCE_VLM_CONCURRENCY", "1"))
    SURVEILLANCE_VLM_MAX_MB: int = int(os.getenv("SURVEILLANCE_VLM_MAX_MB", "20"))
    SURVEILLANCE_VLM_TIMEOUT_S: int = int(os.getenv("SURVEILLANCE_VLM_TIMEOUT_S", "600"))
    SURVEILLANCE_VLM_MAX_IMAGE_DIM: int = int(os.getenv("SURVEILLANCE_VLM_MAX_IMAGE_DIM", "512"))
    SURVEILLANCE_VLM_NUM_PREDICT: int = int(os.getenv("SURVEILLANCE_VLM_NUM_PREDICT", "160"))
    SURVEILLANCE_UNIFORM_MODEL_PROVIDER: str = os.getenv("SURVEILLANCE_UNIFORM_MODEL_PROVIDER", "pillow_hsv")
    SURVEILLANCE_UNIFORM_ONNX_MODEL_PATH: Optional[str] = os.getenv("SURVEILLANCE_UNIFORM_ONNX_MODEL_PATH")
    SURVEILLANCE_UNIFORM_HTTP_URL: Optional[str] = os.getenv("SURVEILLANCE_UNIFORM_HTTP_URL")
    SURVEILLANCE_UNIFORM_TIMEOUT_S: float = float(os.getenv("SURVEILLANCE_UNIFORM_TIMEOUT_S", "15.0"))
    SURVEILLANCE_UNIFORM_CONFIDENCE_THRESHOLD: float = float(
        os.getenv("SURVEILLANCE_UNIFORM_CONFIDENCE_THRESHOLD", "0.78")
    )
    SURVEILLANCE_FACE_PROVIDER: str = os.getenv("SURVEILLANCE_FACE_PROVIDER", "pillow_local")
    SURVEILLANCE_FACE_ONNX_DETECTOR_PATH: Optional[str] = os.getenv("SURVEILLANCE_FACE_ONNX_DETECTOR_PATH")
    SURVEILLANCE_FACE_ONNX_EMBEDDER_PATH: Optional[str] = os.getenv("SURVEILLANCE_FACE_ONNX_EMBEDDER_PATH")
    SURVEILLANCE_FACE_HTTP_URL: Optional[str] = os.getenv("SURVEILLANCE_FACE_HTTP_URL")
    SURVEILLANCE_FACE_MATCH_THRESHOLD: float = float(
        os.getenv("SURVEILLANCE_FACE_MATCH_THRESHOLD", "0.80")
    )
    SURVEILLANCE_LIVE_WEBRTC_BASE_URL: Optional[str] = os.getenv("SURVEILLANCE_LIVE_WEBRTC_BASE_URL")
    SURVEILLANCE_LIVE_HLS_BASE_URL: Optional[str] = os.getenv("SURVEILLANCE_LIVE_HLS_BASE_URL")
    SURVEILLANCE_LIVE_TOKEN_TTL_SECONDS: int = int(os.getenv("SURVEILLANCE_LIVE_TOKEN_TTL_SECONDS", "300"))
    SURVEILLANCE_MEDIAMTX_WEBHOOK_SECRET: Optional[str] = os.getenv("SURVEILLANCE_MEDIAMTX_WEBHOOK_SECRET")

    # Observability & Sentry
    SENTRY_DSN: Optional[str] = os.getenv("SENTRY_DSN")
    SENTRY_TRACES_SAMPLE_RATE: float = float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0.1"))

    # Email notifications (Resend primary, SMTP / console fallback)
    RESEND_API_KEY: Optional[str] = os.getenv("RESEND_API_KEY")
    MAIL_FROM: str = os.getenv("MAIL_FROM", "TocManager <no-reply@tocmanager.locarapide.com>")
    FRONTEND_BASE_URL: str = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000")
    SMTP_HOST: Optional[str] = os.getenv("SMTP_HOST")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER: Optional[str] = os.getenv("SMTP_USER")
    SMTP_PASSWORD: Optional[str] = os.getenv("SMTP_PASSWORD")

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> List[str]:
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [item.strip() for item in raw.split(",") if item.strip()]
        if isinstance(value, (list, tuple)):
            return [str(item).strip() for item in value if str(item).strip()]
        return []

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        if isinstance(self.BACKEND_CORS_ORIGINS, str):
            self.BACKEND_CORS_ORIGINS = self.parse_cors_origins(self.BACKEND_CORS_ORIGINS)

        if self.ENVIRONMENT.strip().lower() == "production":
            key = (self.SECRET_KEY or "").strip()
            if (
                not key
                or len(key) < MIN_PROD_SECRET_LENGTH
                or key == DEFAULT_DEV_SECRET_KEY
                or "change-in-production" in key.lower()
                or "replace-with" in key.lower()
            ):
                raise ValueError(
                    "SECRET_KEY must be set to a unique secret of at least 32 characters in production."
                )
            if "*" in self.BACKEND_CORS_ORIGINS:
                raise ValueError(
                    "BACKEND_CORS_ORIGINS cannot contain '*' when allow_credentials=True in production."
                )
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
    )


settings = Settings()
