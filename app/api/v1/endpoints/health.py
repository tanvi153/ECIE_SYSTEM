"""
Health & Readiness Endpoints for E-CIE FastAPI Backend.

- `/health`: Lightweight root liveness probe (zero DB dependency).
- `/api/v1/health`: Versioned API liveness probe with service metadata.
- `/api/v1/health/ready`: Readiness probe verifying PostgreSQL connectivity
  and presence of required serialized ML model artifacts.
"""

from datetime import datetime, timezone
from typing import Dict

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text

from app.api.v1.deps import get_app_settings
from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger("app.health")

root_health_router = APIRouter(tags=["Health"])
api_health_router = APIRouter(prefix="/health", tags=["Health"])


def check_database_connectivity(database_url: str) -> Dict[str, object]:
    """Performs a short-timeout PostgreSQL liveness check (`SELECT 1`)."""
    engine = None
    try:
        engine = create_engine(
            database_url,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 3},
        )
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1;")).scalar()
            return {"status": "ok" if result == 1 else "error"}
    except Exception as exc:
        logger.warning("Database readiness check failed: %s", exc)
        return {"status": "unavailable", "detail": type(exc).__name__}
    finally:
        if engine is not None:
            engine.dispose()


def _check_artifact(path) -> Dict[str, object]:
    exists = path.exists() and path.is_file()
    return {
        "status": "ok" if exists else "missing",
        "path": path.name,
    }


@root_health_router.get(
    "/health",
    summary="Root liveness check",
    description="Lightweight process liveness probe with no external dependencies.",
)
async def root_health() -> Dict[str, str]:
    return {"status": "ok"}


@api_health_router.get(
    "",
    summary="API v1 liveness check",
    description="Returns service metadata and current UTC timestamp.",
)
async def api_health(settings: Settings = Depends(get_app_settings)) -> Dict[str, str]:
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@api_health_router.get(
    "/ready",
    summary="API v1 readiness check",
    description="Checks PostgreSQL connectivity and ML artifact availability.",
)
async def api_readiness(settings: Settings = Depends(get_app_settings)) -> JSONResponse:
    db_status = check_database_connectivity(settings.database_url)
    sentiment_status = _check_artifact(settings.sentiment_pipeline_path)
    recommender_status = _check_artifact(settings.recommender_model_path)

    models_ok = sentiment_status["status"] == "ok" and recommender_status["status"] == "ok"
    db_ok = db_status["status"] == "ok"
    db_required = settings.analytics_data_mode == "database"

    is_ready = models_ok and (db_ok if db_required else True)
    overall = "ready" if (models_ok and db_ok) else ("degraded" if is_ready else "not_ready")

    payload = {
        "status": overall,
        "mode": settings.analytics_data_mode,
        "checks": {
            "database": db_status,
            "sentiment_model": sentiment_status,
            "recommender_model": recommender_status,
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    code = status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=payload)
