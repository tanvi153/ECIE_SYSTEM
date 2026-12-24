"""
Smart Product Recommender Pydantic v2 Schemas.
"""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import PaginationMeta


class CatalogItem(BaseModel):
    parent_asin: str
    product_title: str
    category: str
    main_category: str = ""
    price: Optional[float] = Field(default=None, ge=0.0)
    avg_rating: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    review_count: int = Field(ge=0, default=0)


class CatalogResponse(BaseModel):
    items: List[CatalogItem]
    pagination: PaginationMeta


class RecommendationQueryRequest(BaseModel):
    mode: Literal["asin", "text"] = "text"
    query: str = Field(..., min_length=1, max_length=500, description="Product parent_asin or natural-language query.")
    ranking: Literal["smart", "semantic"] = "smart"
    min_rating: float = Field(default=3.0, ge=1.0, le=5.0)
    top_n: int = Field(default=5, ge=1, le=15)

    @field_validator("query")
    @classmethod
    def _clean_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Query cannot be empty or whitespace only.")
        return cleaned


class RecommendedProduct(BaseModel):
    rank: int = Field(ge=1)
    parent_asin: str
    product_title: str
    category: str
    main_category: str = ""
    price: Optional[float] = Field(default=None, ge=0.0)
    avg_rating: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    review_count: int = Field(ge=0, default=0)
    similarity_score: float = Field(ge=0.0, le=1.0)
    composite_score: float = Field(ge=0.0, le=1.0)
    is_top_rated: bool = False


class RecommendationResponse(BaseModel):
    query: str
    mode: Literal["asin", "text"]
    ranking: Literal["smart", "semantic"]
    min_rating: float
    target_product: Optional[CatalogItem] = None
    recommendations: List[RecommendedProduct]
    message: Optional[str] = None
