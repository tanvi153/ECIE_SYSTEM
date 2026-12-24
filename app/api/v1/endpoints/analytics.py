"""
Merchant Analytics & Dashboard REST API Endpoints (`/api/v1/analytics`).
"""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.deps import get_db, get_ml_registry, resolve_store_scope
from app.schemas.analytics import (
    BenchmarksResponse,
    DashboardKPIs,
    MacroTrendsResponse,
    ProductMatrixResponse,
    VoCResponse,
)
from app.schemas.common import ErrorResponse
from app.services import analytics_service
from app.services.ml_registry import MLRegistry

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
    registry: MLRegistry = Depends(get_ml_registry),
    db: Session = Depends(get_db),
) -> DashboardKPIs:
    data = analytics_service.get_dashboard_kpis(
        registry.get_seller_catalog_df(),
        registry.get_powerbi_master_df(),
        store_id=store_id,
        db=db,
    )
    return DashboardKPIs(**data)


@router.get(
    "/voice-of-customer",
    response_model=VoCResponse,
    summary="Get Voice of Customer drivers, advisories, and negative feedback feed",
)
def get_voice_of_customer(
    store_id: Optional[int] = Depends(resolve_store_scope),
    limit: int = Query(default=10, ge=1, le=50),
    registry: MLRegistry = Depends(get_ml_registry),
    db: Session = Depends(get_db),
) -> VoCResponse:
    data = analytics_service.get_voice_of_customer(
        registry.get_seller_catalog_df(),
        registry.get_seller_feedback(),
        store_id=store_id,
        limit=limit,
        db=db,
    )
    return VoCResponse(**data)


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
    registry: MLRegistry = Depends(get_ml_registry),
    db: Session = Depends(get_db),
) -> ProductMatrixResponse:
    data = analytics_service.get_products_matrix(
        registry.get_seller_catalog_df(),
        store_id=store_id,
        category=category,
        tier=tier,
        page=page,
        page_size=page_size,
        db=db,
    )
    return ProductMatrixResponse(**data)


@router.get(
    "/benchmarks",
    response_model=BenchmarksResponse,
    summary="Get competitor benchmarks and price-tier satisfaction breakdown",
)
def get_benchmarks(
    store_id: Optional[int] = Depends(resolve_store_scope),
    registry: MLRegistry = Depends(get_ml_registry),
    db: Session = Depends(get_db),
) -> BenchmarksResponse:
    data = analytics_service.get_benchmarks(
        registry.get_seller_catalog_df(),
        store_id=store_id,
        db=db,
    )
    return BenchmarksResponse(**data)


@router.get(
    "/trends",
    response_model=MacroTrendsResponse,
    summary="Get macro marketplace category sentiment and yearly rating trends",
)
def get_macro_trends(
    category: Optional[str] = Query(default=None, max_length=255),
    year_from: Optional[int] = Query(default=None, ge=1998, le=2030),
    year_to: Optional[int] = Query(default=None, ge=1998, le=2030),
    _store_id: Optional[int] = Depends(resolve_store_scope),
    registry: MLRegistry = Depends(get_ml_registry),
) -> MacroTrendsResponse:
    data = analytics_service.get_macro_trends(
        registry.get_powerbi_master_df(),
        category=category,
        year_from=year_from,
        year_to=year_to,
    )
    return MacroTrendsResponse(**data)
