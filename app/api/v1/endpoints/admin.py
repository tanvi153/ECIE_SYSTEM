"""
Platform Administrator REST API Endpoints (`/api/v1/admin`).
"""

from typing import List

from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import get_ml_registry, require_admin
from app.db.models import MerchantAccount
from app.schemas.analytics import AdminOverviewResponse, StoreOption
from app.schemas.common import ErrorResponse
from app.services import analytics_service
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
    _admin: MerchantAccount = Depends(require_admin),
    registry: MLRegistry = Depends(get_ml_registry),
) -> AdminOverviewResponse:
    data = analytics_service.get_admin_overview(
        registry.get_seller_catalog_df(),
        registry.get_powerbi_master_df(),
        sentiment_classes=registry.get_sentiment_classes(),
    )
    return AdminOverviewResponse(**data)


@router.get(
    "/stores",
    response_model=List[StoreOption],
    summary="List all monitored flagship storefronts (admin only)",
)
def list_admin_stores(
    search: str | None = Query(default=None, max_length=100),
    _admin: MerchantAccount = Depends(require_admin),
    registry: MLRegistry = Depends(get_ml_registry),
) -> List[StoreOption]:
    stores = analytics_service.list_monitored_stores(
        registry.get_seller_catalog_df(),
        search=search,
    )
    return [StoreOption(**item) for item in stores]
