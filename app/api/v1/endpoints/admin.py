"""
Platform Administrator REST API Contracts (`/api/v1/admin`).

Strictly restricted to `role == 'admin'`. Business logic migrates in Phase 6.
"""

from typing import List

from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import require_admin
from app.core.exceptions import NotImplementedFeatureError
from app.db.models import MerchantAccount
from app.schemas.analytics import AdminOverviewResponse, StoreOption
from app.schemas.common import ErrorResponse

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
) -> AdminOverviewResponse:
    raise NotImplementedFeatureError(
        "Admin overview logic will be migrated in Phase 6.",
        details={"endpoint": "admin.overview"},
    )


@router.get(
    "/stores",
    response_model=List[StoreOption],
    summary="List all monitored flagship storefronts (admin only)",
)
def list_admin_stores(
    search: str | None = Query(default=None, max_length=100),
    _admin: MerchantAccount = Depends(require_admin),
) -> List[StoreOption]:
    raise NotImplementedFeatureError(
        "Admin store listing logic will be migrated in Phase 6.",
        details={"endpoint": "admin.stores", "search": search},
    )
