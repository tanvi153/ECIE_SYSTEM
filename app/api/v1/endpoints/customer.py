"""
Individual Customer REST API Endpoints (`/api/v1/customer`).

All routes strictly require `CUSTOMER` role via `require_customer`.
Only product-level discovery, authentic review analysis, and hero alternative
recommendations are exposed — never merchant store analytics or admin data.
"""

from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.v1.deps import get_db, get_ml_registry, require_customer
from app.db.models import Account
from app.schemas.common import ErrorResponse
from app.schemas.customer import (
    CustomerCategoryItem,
    CustomerExploreResponse,
    CustomerHomeResponse,
    HeroRecommendationsResponse,
    ProductAnalysisResponse,
)
from app.services import customer_service
from app.services.ml_registry import MLRegistry

router = APIRouter(
    prefix="/customer",
    tags=["Customer"],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)


@router.get(
    "/home",
    response_model=CustomerHomeResponse,
    summary="Customer discovery homepage payload (categories, top-rated & hero products)",
)
def get_customer_home(
    _customer: Account = Depends(require_customer),
    registry: MLRegistry = Depends(get_ml_registry),
) -> CustomerHomeResponse:
    data = customer_service.get_customer_home(registry.get_price_vs_rating_df())
    return CustomerHomeResponse(**data)


@router.get(
    "/categories",
    response_model=List[CustomerCategoryItem],
    summary="List reviewed product categories for customer browsing",
)
def list_customer_categories(
    _customer: Account = Depends(require_customer),
    registry: MLRegistry = Depends(get_ml_registry),
) -> List[CustomerCategoryItem]:
    items = customer_service.get_categories(registry.get_price_vs_rating_df())
    return [CustomerCategoryItem(**item) for item in items]


@router.get(
    "/products",
    response_model=CustomerExploreResponse,
    summary="Search, filter, sort, and paginate reviewed products",
)
def explore_customer_products(
    search: Optional[str] = Query(default=None, max_length=120),
    category: Optional[str] = Query(default=None, max_length=120),
    min_rating: Optional[float] = Query(default=None, ge=1.0, le=5.0),
    min_price: Optional[float] = Query(default=None, ge=0.0),
    max_price: Optional[float] = Query(default=None, ge=0.0),
    sort: Literal[
        "most_reviewed",
        "top_rated",
        "highest_sentiment",
        "price_asc",
        "price_desc",
    ] = Query(default="most_reviewed"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=18, ge=1, le=60),
    _customer: Account = Depends(require_customer),
    registry: MLRegistry = Depends(get_ml_registry),
) -> CustomerExploreResponse:
    data = customer_service.explore_products(
        registry.get_price_vs_rating_df(),
        search=search,
        category=category,
        min_rating=min_rating,
        min_price=min_price,
        max_price=max_price,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    return CustomerExploreResponse(**data)


@router.get(
    "/products/{parent_asin}",
    response_model=ProductAnalysisResponse,
    summary="Analyze a single product using real customer reviews and extracted themes",
    responses={404: {"model": ErrorResponse}},
)
def analyze_customer_product(
    parent_asin: str = Path(..., min_length=4, max_length=32),
    sample_limit: int = Query(default=5, ge=1, le=20),
    _customer: Account = Depends(require_customer),
    registry: MLRegistry = Depends(get_ml_registry),
    db: Session = Depends(get_db),
) -> ProductAnalysisResponse:
    data = customer_service.analyze_product(
        registry.get_price_vs_rating_df(),
        parent_asin=parent_asin,
        db=db,
        sample_limit=sample_limit,
    )
    return ProductAnalysisResponse(**data)


@router.get(
    "/products/{parent_asin}/recommendations",
    response_model=HeroRecommendationsResponse,
    summary="Get hero alternative product recommendations with explanations",
    responses={404: {"model": ErrorResponse}},
)
def get_customer_hero_recommendations(
    parent_asin: str = Path(..., min_length=4, max_length=32),
    top_n: int = Query(default=5, ge=1, le=15),
    _customer: Account = Depends(require_customer),
    registry: MLRegistry = Depends(get_ml_registry),
) -> HeroRecommendationsResponse:
    data = customer_service.get_hero_alternatives(
        registry.get_price_vs_rating_df(),
        parent_asin=parent_asin,
        top_n=top_n,
    )
    return HeroRecommendationsResponse(**data)
