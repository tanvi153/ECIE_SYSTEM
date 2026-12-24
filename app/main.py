"""
FastAPI Application Factory and Entry Point for E-CIE.

Run locally with:
    uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
"""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1.endpoints.health import root_health_router
from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.db.session import dispose_db, init_db
from app.middleware.csrf import CSRFOriginMiddleware
from app.middleware.rate_limit import RateLimitMiddleware, SlidingWindowLimiter
from app.middleware.request_logging import RequestLoggingMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.services.ml_registry import MLRegistry
from app.web.routes import router as web_router

STATIC_DIR = Path(__file__).resolve().parent / "static"

OPENAPI_TAGS = [
    {"name": "Health", "description": "Service liveness and dependency readiness probes."},
    {"name": "Authentication", "description": "Merchant/admin login, logout, profile, and revocable session endpoints."},
    {"name": "Analytics", "description": "Tenant-scoped merchant KPIs, Voice of Customer, product matrix, benchmarks, and trends."},
    {"name": "Admin", "description": "Platform administrator multi-store marketplace analytics."},
    {"name": "Customer", "description": "Individual customer product discovery, real review analysis, and hero alternative recommendations."},
    {"name": "Sentiment & XAI", "description": "Real-time review sentiment classification with structured XAI token attribution."},
    {"name": "Bulk Audit", "description": "Batch review sentiment auditing (JSON, CSV/TSV/XLSX upload, CSV export)."},
    {"name": "Recommendations", "description": "Content-based product recommendation engine with Smart Business ranking."},
]


def create_app(settings: Settings | None = None) -> FastAPI:
    """Creates and configures a FastAPI application instance."""
    app_settings = settings or get_settings()
    configure_logging(app_settings.log_level)
    logger = get_logger("app.main")

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.settings = app_settings
        application.state.db_engine = init_db(app_settings.database_url)
        registry = MLRegistry(app_settings)
        if app_settings.app_env != "testing" and not app_settings.lazy_load_models:
            registry.load_all()
        application.state.registry = registry
        logger.info(
            "Starting %s v%s [env=%s, mode=%s, db=%s]",
            app_settings.app_name,
            app_settings.app_version,
            app_settings.app_env,
            app_settings.analytics_data_mode,
            app_settings.db_name,
        )
        try:
            yield
        finally:
            registry.clear()
            dispose_db()
            logger.info("Shutting down %s", app_settings.app_name)

    application = FastAPI(
        title=app_settings.app_name,
        version=app_settings.app_version,
        description=(
            "Modular REST API backend for the Enterprise E-Commerce Intelligence Engine "
            "(E-CIE) Merchant SaaS Dashboard. Supports versioned endpoints under "
            f"`{app_settings.api_v1_prefix}`."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
    )

    # Centralized exception handling
    register_exception_handlers(application)

    # Middleware (outermost runs first — added last runs first)
    rate_limiter = SlidingWindowLimiter()
    application.state.rate_limiter = rate_limiter

    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )
    application.add_middleware(
        CSRFOriginMiddleware,
        session_cookie_name=app_settings.session_cookie_name,
        allowed_origins=app_settings.cors_origins_list,
    )
    application.add_middleware(
        RateLimitMiddleware,
        enabled=app_settings.rate_limit_enabled,
        login_limit_per_min=app_settings.login_rate_limit_per_min,
        api_limit_per_min=app_settings.api_rate_limit_per_min,
        limiter=rate_limiter,
    )
    application.add_middleware(
        SecurityHeadersMiddleware,
        enable_hsts=app_settings.cookie_secure,
    )
    application.add_middleware(RequestLoggingMiddleware)

    # Static assets & routers
    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    application.include_router(root_health_router)
    application.include_router(api_v1_router, prefix=app_settings.api_v1_prefix)
    application.include_router(web_router)

    return application


app = create_app()
