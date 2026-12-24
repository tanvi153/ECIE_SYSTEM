"""
Smart Product Recommender REST API Endpoints (`/api/v1/recommendations`).
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import get_ml_registry, require_merchant
from app.db.models import Account
from app.schemas.common import ErrorResponse
from app.schemas.recommendation import (
    CatalogResponse,
    RecommendationQueryRequest,
    RecommendationResponse,
)
from app.services import recommender_service
from app.services.ml_registry import MLRegistry

router = APIRouter(
    prefix="/recommendations",
    tags=["Recommendations"],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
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
    _user: Account = Depends(require_merchant),
    registry: MLRegistry = Depends(get_ml_registry),
) -> CatalogResponse:
    _, catalog_df, _ = registry.require_recommender()
    result = recommender_service.list_catalog(
        catalog_df,
        search=search,
        page=page,
        page_size=page_size,
    )
    return CatalogResponse(**result)


@router.post(
    "/query",
    response_model=RecommendationResponse,
    summary="Get Smart Business or Semantic product recommendations",
)
def query_recommendations(
    payload: RecommendationQueryRequest,
    _user: Account = Depends(require_merchant),
    registry: MLRegistry = Depends(get_ml_registry),
) -> RecommendationResponse:
    bundle, catalog_df, asin_to_idx = registry.require_recommender()
    result = recommender_service.query_recommendations(
        bundle,
        catalog_df,
        asin_to_idx,
        mode=payload.mode,
        query=payload.query,
        ranking=payload.ranking,
        min_rating=payload.min_rating,
        top_n=payload.top_n,
    )
    return RecommendationResponse(**result)
