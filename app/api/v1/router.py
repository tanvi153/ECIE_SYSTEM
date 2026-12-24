"""
API v1 Router Aggregator.

Mounts all v1 REST API sub-routers under the configured prefix (`/api/v1`).
Additional domain routers (auth, analytics, admin, sentiment, audit,
recommendations) will be registered here in Phases 5 and 6.
"""

from fastapi import APIRouter

from app.api.v1.endpoints.health import api_health_router

api_v1_router = APIRouter()
api_v1_router.include_router(api_health_router)
