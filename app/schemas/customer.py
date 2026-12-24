"""
Pydantic v2 Schemas for the Individual Customer Portal (`/api/v1/customer`).

Strictly exposes product-level research data — zero merchant store analytics
or administrator marketplace data.
"""

from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.common import PaginationMeta


class CustomerCategoryItem(BaseModel):
    category: str
    product_count: int = Field(ge=0)
    total_reviews: int = Field(ge=0)
    avg_rating: float = Field(ge=0.0, le=5.0)


class CustomerProductCard(BaseModel):
    parent_asin: str
    product_title: str
    category: str
    price: float = Field(ge=0.0)
    price_tier: str
    total_reviews: int = Field(ge=0)
    avg_rating: float = Field(ge=0.0, le=5.0)
    positive_pct: float = Field(ge=0.0, le=100.0)
    quality_label: str
    title_is_placeholder: bool = False


class CustomerHomeResponse(BaseModel):
    categories: List[CustomerCategoryItem]
    top_rated_products: List[CustomerProductCard]
    hero_products: List[CustomerProductCard]
    catalog_size: int = Field(ge=0)


class CustomerExploreResponse(BaseModel):
    items: List[CustomerProductCard]
    pagination: PaginationMeta


class ReviewTheme(BaseModel):
    term: str
    mentions: int = Field(ge=1)


class RealCustomerReview(BaseModel):
    rating: float = Field(ge=1.0, le=5.0)
    sentiment: str
    verified_purchase: bool
    helpful_vote: int = Field(ge=0)
    review_title: str
    review_text: str


class ProductAnalysisResponse(BaseModel):
    product: CustomerProductCard
    positive_reviews: int = Field(ge=0)
    negative_reviews: int = Field(ge=0)
    neutral_reviews: int = Field(ge=0)
    positive_pct: float = Field(ge=0.0, le=100.0)
    negative_pct: float = Field(ge=0.0, le=100.0)
    neutral_pct: float = Field(ge=0.0, le=100.0)
    verified_purchase_pct: Optional[float] = None
    quality_summary: str
    appreciated_themes: List[ReviewTheme]
    complaint_themes: List[ReviewTheme]
    inferred_topics: List[str] = Field(default_factory=list)
    positive_reviews_sample: List[RealCustomerReview]
    negative_reviews_sample: List[RealCustomerReview]
    reviews_source: str = "database"
    disclaimer: str = (
        "Insights reflect historical Amazon review records only. "
        "No product specifications, live prices, or purchase links are provided."
    )


class HeroAlternativeItem(BaseModel):
    rank: int = Field(ge=1)
    product: CustomerProductCard
    hero_score: float = Field(ge=0.0, le=1.0)
    similarity_score: float = Field(ge=0.0, le=1.0)
    rating_delta: float
    sentiment_delta_pct: float
    why_recommended: List[str]


class HeroRecommendationsResponse(BaseModel):
    target_product: CustomerProductCard
    alternatives: List[HeroAlternativeItem]
    note: str = (
        "Recommendations balance category/price relevance, rating, positive sentiment, "
        "and review volume. Higher score does not guarantee a product is objectively best "
        "for every use case."
    )
