"""
Merchant Analytics & Dashboard REST API Contracts (`/api/v1/analytics`).

Routes enforce authentication and strict storefront scope (`resolve_store_scope`).
Business logic migration runs in Phase 6 (`app.services.analytics_service`).
"""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import resolve_store_scope
from app.core.exceptions import NotImplementedFeatureError
from app.schemas.analytics import (
    BenchmarksResponse,
    DashboardKPIs,
    MacroTrendsResponse,
    ProductMatrixResponse,
    VoCResponse,
)
from app.schemas.common import ErrorResponse

router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)


@router.get(
    "/dashboard",
    response_model=DashboardKPIs,
    summary="Get merchant dashboard KPIs",
)
def get_dashboard(
    store_id: Optional[int] = Depends(resolve_store_scope),
) -> DashboardKPIs:
    raise NotImplementedFeatureError(
        "Dashboard analytics logic will be migrated in Phase 6.",
        details={"endpoint": "analytics.dashboard", "store_id": store_id},
    )


@router.get(
    "/voice-of-customer",
    response_model=VoCResponse,
    summary="Get Voice of Customer drivers, advisories, and negative feedback feed",
)
def get_voice_of_customer(
    store_id: Optional[int] = Depends(resolve_store_scope),
    limit: int = Query(default=10, ge=1, le=50),
) -> VoCResponse:
    raise NotImplementedFeatureError(
        "Voice of Customer logic will be migrated in Phase 6.",
        details={"endpoint": "analytics.voice_of_customer", "store_id": store_id, "limit": limit},
    )


@router.get(
    "/products",
    response_model=ProductMatrixResponse,
    summary="Get hero, at-risk, and paginated catalog performance matrix",
)
def get_products_matrix(
    store_id: Optional[int] = Depends(resolve_store_scope),
    category: Optional[str] = Query(default=None, max_length=255),
    tier: Optional[Literal["hero", "standard", "at_risk"]] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> ProductMatrixResponse:
    raise NotImplementedFeatureError(
        "Product matrix logic will be migrated in Phase 6.",
        details={
            "endpoint": "analytics.products",
            "store_id": store_id,
            "category": category,
            "tier": tier,
            "page": page,
            "page_size": page_size,
        },
    )


@router.get(
    "/benchmarks",
    response_model=BenchmarksResponse,
    summary="Get competitor benchmarks and price-tier satisfaction breakdown",
)
def get_benchmarks(
    store_id: Optional[int] = Depends(resolve_store_scope),
) -> BenchmarksResponse:
    raise NotImplementedFeatureError(
        "Benchmark analytics logic will be migrated in Phase 6.",
        details={"endpoint": "analytics.benchmarks", "store_id": store_id},
    )


@router.get(
    "/trends",
    response_model=MacroTrendsResponse,
    summary="Get macro marketplace category sentiment and yearly rating trends",
)
def get_macro_trends(
    category: Optional[str] = Query(default=None, max_length=255),
    year_from: Optional[int] = Query(default=None, ge=1998, le=2030),
    year_to: Optional[int] = Query(default=None, ge=1998, le=2030),
    store_id: Optional[int] = Depends(resolve_store_scope),
) -> MacroTrendsResponse:
    raise NotImplementedFeatureError(
        "Macro trends logic will be migrated in Phase 6.",
        details={
            "endpoint": "analytics.trends",
            "store_id": store_id,
            "category": category,
            "year_from": year_from,
            "year_to": year_to,
        },
    )
