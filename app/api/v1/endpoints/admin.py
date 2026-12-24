"""
Platform Administrator REST API Endpoints (`/api/v1/admin`).

Provides marketplace-level analytics across all 25 monitored brands.
All routes strictly require `ADMIN` role via `require_admin`.
Merchant-specific AI tools are intentionally NOT exposed here.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, Path, Query

from app.api.v1.deps import get_ml_registry, require_admin
from app.core.exceptions import ValidationAppError
from app.db.models import Account
from app.schemas.admin import (
    AdminDashboardResponse,
    AdminStoreCompareResponse,
    AdminStoreDetailResponse,
    CatalogIntelligenceResponse,
)
from app.schemas.analytics import (
    AdminOverviewResponse,
    MacroTrendsResponse,
    StoreOption,
)
from app.schemas.common import ErrorResponse
from app.services import admin_service, analytics_service
from app.services.ml_registry import MLRegistry

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)


@router.get(
    "/overview",
    response_model=AdminOverviewResponse,
    summary="Global multi-store marketplace overview (admin only)",
)
def get_admin_overview(
    _admin: Account = Depends(require_admin),
    registry: MLRegistry = Depends(get_ml_registry),
) -> AdminOverviewResponse:
    data = analytics_service.get_admin_overview(
        registry.get_seller_catalog_df(),
        registry.get_powerbi_master_df(),
        sentiment_classes=registry.get_sentiment_classes(),
    )
    return AdminOverviewResponse(**data)


@router.get(
    "/dashboard",
    response_model=AdminDashboardResponse,
    summary="Full marketplace intelligence dashboard (admin only)",
)
def get_admin_dashboard(
    _admin: Account = Depends(require_admin),
    registry: MLRegistry = Depends(get_ml_registry),
) -> AdminDashboardResponse:
    data = admin_service.get_admin_dashboard(
        registry.get_seller_catalog_df(),
        registry.get_powerbi_master_df(),
    )
    return AdminDashboardResponse(**data)


@router.get(
    "/stores",
    response_model=List[StoreOption],
    summary="List all monitored flagship storefronts (admin only)",
)
def list_admin_stores(
    search: str | None = Query(default=None, max_length=100),
    _admin: Account = Depends(require_admin),
    registry: MLRegistry = Depends(get_ml_registry),
) -> List[StoreOption]:
    stores = analytics_service.list_monitored_stores(
        registry.get_seller_catalog_df(),
        search=search,
    )
    return [StoreOption(**item) for item in stores]


def _parse_store_ids(ids: str) -> List[int]:
    parsed: List[int] = []
    for part in ids.split(","):
        cleaned = part.strip()
        if not cleaned:
            continue
        if not cleaned.isdigit() or int(cleaned) <= 0:
            raise ValidationAppError(
                "Query parameter 'ids' must contain comma-separated positive integer store IDs."
            )
        parsed.append(int(cleaned))
    return parsed


@router.get(
    "/stores/compare",
    response_model=AdminStoreCompareResponse,
    summary="Compare 2 to 5 storefronts side-by-side (admin only)",
)
def compare_admin_stores(
    ids: str = Query(..., description="Comma-separated store IDs (2 to 5 distinct stores)."),
    _admin: Account = Depends(require_admin),
    registry: MLRegistry = Depends(get_ml_registry),
) -> AdminStoreCompareResponse:
    store_ids = _parse_store_ids(ids)
    data = admin_service.compare_stores(
        registry.get_seller_catalog_df(),
        store_ids=store_ids,
    )
    return AdminStoreCompareResponse(**data)


@router.get(
    "/stores/{store_id}",
    response_model=AdminStoreDetailResponse,
    summary="Individual storefront analytics deep-dive (admin only)",
    responses={404: {"model": ErrorResponse}},
)
def get_admin_store_detail(
    store_id: int = Path(..., ge=1),
    _admin: Account = Depends(require_admin),
    registry: MLRegistry = Depends(get_ml_registry),
) -> AdminStoreDetailResponse:
    data = admin_service.get_store_detail(
        registry.get_seller_catalog_df(),
        registry.get_powerbi_master_df(),
        store_id=store_id,
    )
    return AdminStoreDetailResponse(**data)


@router.get(
    "/analytics",
    response_model=AdminDashboardResponse,
    summary="Cross-brand marketplace analytics summary (admin only)",
)
def get_admin_analytics(
    _admin: Account = Depends(require_admin),
    registry: MLRegistry = Depends(get_ml_registry),
) -> AdminDashboardResponse:
    data = admin_service.get_admin_dashboard(
        registry.get_seller_catalog_df(),
        registry.get_powerbi_master_df(),
    )
    return AdminDashboardResponse(**data)


@router.get(
    "/catalog",
    response_model=CatalogIntelligenceResponse,
    summary="Cross-brand catalog health and tier breakdown (admin only)",
)
def get_admin_catalog_intelligence(
    _admin: Account = Depends(require_admin),
    registry: MLRegistry = Depends(get_ml_registry),
) -> CatalogIntelligenceResponse:
    data = admin_service.get_catalog_intelligence(registry.get_seller_catalog_df())
    return CatalogIntelligenceResponse(**data)


@router.get(
    "/trends",
    response_model=MacroTrendsResponse,
    summary="Marketplace category sentiment and yearly rating trends (admin only)",
)
def get_admin_trends(
    category: Optional[str] = Query(default=None, max_length=255),
    year_from: Optional[int] = Query(default=None, ge=1998, le=2030),
    year_to: Optional[int] = Query(default=None, ge=1998, le=2030),
    _admin: Account = Depends(require_admin),
    registry: MLRegistry = Depends(get_ml_registry),
) -> MacroTrendsResponse:
    data = analytics_service.get_macro_trends(
        registry.get_powerbi_master_df(),
        category=category,
        year_from=year_from,
        year_to=year_to,
    )
    return MacroTrendsResponse(**data)
