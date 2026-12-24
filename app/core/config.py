"""
Centralized FastAPI Application Settings (Pydantic v2).

Reads configuration from process environment variables and the project `.env`
file while staying aligned with existing `src.config` path conventions.
"""

from functools import lru_cache
from pathlib import Path
from typing import List, Literal, Optional
from urllib.parse import quote_plus

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    """Typed application configuration loaded from environment and `.env`."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE if ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "E-CIE Merchant Intelligence Platform"
    app_version: str = "0.3.0"
    app_env: Literal["development", "testing", "production"] = "development"
    debug: bool = True
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    # Server (Uvicorn defaults)
    host: str = "127.0.0.1"
    port: int = 8000

    # Database (uses existing DB_* env naming)
    db_user: str = "postgres"
    db_pass: str = ""
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "ecie_fastapi_db"
    database_url_override: Optional[str] = Field(default=None, validation_alias="DATABASE_URL")

    # Analytics runtime mode: auto | database | snapshot
    analytics_data_mode: Literal["auto", "database", "snapshot"] = "auto"

    # Security & Sessions (used in Phases 5 & 8)
    secret_key: str = ""
    session_cookie_name: str = "ecie_session"
    session_ttl_hours: int = 24
    cookie_secure: bool = False
    cors_origins: str = "http://127.0.0.1:8000,http://localhost:8000"
    rate_limit_enabled: bool = True
    login_rate_limit_per_min: int = 10
    api_rate_limit_per_min: int = 60

    # Upload guardrails (used in Phases 6 & 8)
    max_upload_mb: int = 10
    max_batch_rows: int = 50000

    # Memory optimization for constrained hosts (e.g., Render Free 512 MB RAM)
    lazy_load_models: bool = False
    single_model_mode: bool = False

    # MLflow & Paths
    mlflow_experiment_name: str = "ECIE_Sentiment_Analysis"
    mlflow_tracking_uri: str = f"sqlite:///{(PROJECT_ROOT / 'experiments' / 'mlflow.db').as_posix()}"
    data_dir: Path = PROJECT_ROOT / "data"
    models_dir: Path = PROJECT_ROOT / "models"

    @field_validator("api_v1_prefix")
    @classmethod
    def _normalize_prefix(cls, value: str) -> str:
        prefix = value.strip()
        if not prefix.startswith("/"):
            prefix = f"/{prefix}"
        return prefix.rstrip("/") or "/api/v1"

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        return value.strip().upper()

    @model_validator(mode="after")
    def _validate_production_requirements(self) -> "Settings":
        if self.app_env == "production":
            if self.debug:
                self.debug = False
            if len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must be at least 32 characters in production.")
        return self

    @property
    def database_url(self) -> str:
        """Builds the SQLAlchemy PostgreSQL connection URI safely."""
        if self.database_url_override:
            override = self.database_url_override.strip()
            if override.startswith("postgres://"):
                return override.replace("postgres://", "postgresql+psycopg2://", 1)
            if override.startswith("postgresql://"):
                return override.replace("postgresql://", "postgresql+psycopg2://", 1)
            return override
        encoded_user = quote_plus(self.db_user)
        if self.db_pass:
            encoded_pass = quote_plus(self.db_pass)
            auth = f"{encoded_user}:{encoded_pass}"
        else:
            auth = encoded_user
        return f"postgresql+psycopg2://{auth}@{self.db_host}:{self.db_port}/{self.db_name}"

    @property
    def cors_origins_list(self) -> List[str]:
        """Parses comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def sentiment_pipeline_path(self) -> Path:
        return self.models_dir / "sentiment_pipeline.joblib"

    @property
    def recommender_model_path(self) -> Path:
        return self.models_dir / "recommender.joblib"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Returns a cached singleton Settings instance."""
    return Settings()
