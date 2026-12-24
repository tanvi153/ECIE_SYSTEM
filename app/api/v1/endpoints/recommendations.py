"""
Smart Product Recommender REST API Contracts (`/api/v1/recommendations`).

Protected by merchant/admin authentication. Business logic migrates in Phase 6.
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import get_current_user
from app.core.exceptions import NotImplementedFeatureError
from app.db.models import MerchantAccount
from app.schemas.common import ErrorResponse
from app.schemas.recommendation import (
    CatalogResponse,
    RecommendationQueryRequest,
    RecommendationResponse,
)

router = APIRouter(
    prefix="/recommendations",
    tags=["Recommendations"],
    responses={401: {"model": ErrorResponse}},
)


@router.get(
    "/catalog",
    response_model=CatalogResponse,
    summary="Paginated searchable product catalog for recommendation lookups",
)
def get_catalog(
    search: Optional[str] = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _user: MerchantAccount = Depends(get_current_user),
) -> CatalogResponse:
    raise NotImplementedFeatureError(
        "Recommender catalog listing will be migrated in Phase 6.",
        details={"endpoint": "recommendations.catalog", "search": search, "page": page, "page_size": page_size},
    )


@router.post(
    "/query",
    response_model=RecommendationResponse,
    summary="Get Smart Business or Semantic product recommendations",
)
def query_recommendations(
    payload: RecommendationQueryRequest,
    _user: MerchantAccount = Depends(get_current_user),
) -> RecommendationResponse:
    raise NotImplementedFeatureError(
        "Recommender query logic will be migrated in Phase 6.",
        details={
            "endpoint": "recommendations.query",
            "mode": payload.mode,
            "ranking": payload.ranking,
            "top_n": payload.top_n,
        },
    )
