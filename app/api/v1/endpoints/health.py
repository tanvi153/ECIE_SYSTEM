"""
Health & Readiness Endpoints for E-CIE FastAPI Backend.

- `/health`: Lightweight root liveness probe (zero DB dependency).
- `/api/v1/health`: Versioned API liveness probe with service metadata.
- `/api/v1/health/ready`: Readiness probe verifying PostgreSQL connectivity
  and presence of required serialized ML model artifacts.
"""

from datetime import datetime, timezone
from typing import Dict

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse

from app.api.v1.deps import get_app_settings
from app.core.config import Settings
from app.core.logging import get_logger
from app.db.session import check_db_connectivity

logger = get_logger("app.health")

root_health_router = APIRouter(tags=["Health"])
api_health_router = APIRouter(prefix="/health", tags=["Health"])


def check_database_connectivity(database_url: str, engine=None) -> Dict[str, object]:
    """Checks PostgreSQL connectivity using the shared pooled engine when provided."""
    if engine is not None:
        return check_db_connectivity(engine)
    from app.db.session import build_engine

    temp_engine = None
    try:
        temp_engine = build_engine(database_url)
        return check_db_connectivity(temp_engine)
    finally:
        if temp_engine is not None:
            temp_engine.dispose()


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
async def api_readiness(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> JSONResponse:
    shared_engine = getattr(request.app.state, "db_engine", None)
    db_status = check_database_connectivity(settings.database_url, engine=shared_engine)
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
