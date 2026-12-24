"""
API v1 Router Aggregator.

Mounts all versioned REST API routers under the configured prefix (`/api/v1`).
"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin,
    analytics,
    audit,
    auth,
    customer,
    recommendations,
    sentiment,
)
from app.api.v1.endpoints.health import api_health_router

api_v1_router = APIRouter()
api_v1_router.include_router(api_health_router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(analytics.router)
api_v1_router.include_router(admin.router)
api_v1_router.include_router(customer.router)
api_v1_router.include_router(sentiment.router)
api_v1_router.include_router(audit.router)
api_v1_router.include_router(recommendations.router)
