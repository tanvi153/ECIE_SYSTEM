"""
Merchant Analytics, Dashboard & Admin Overview Pydantic v2 Schemas.
"""

from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.common import PaginationMeta


class StoreOption(BaseModel):
    store_id: Optional[int] = None
    store_name: str
    total_products: int = Field(ge=0, default=0)
    total_reviews: int = Field(ge=0, default=0)


class DashboardKPIs(BaseModel):
    store_id: Optional[int] = None
    store_name: str
    total_reviews: int = Field(ge=0)
    avg_rating: float = Field(ge=0.0, le=5.0)
    positive_reviews: int = Field(ge=0)
    negative_reviews: int = Field(ge=0)
    neutral_reviews: int = Field(ge=0, default=0)
    net_sentiment_score: float = Field(ge=-100.0, le=100.0)
    dissatisfaction_rate: float = Field(ge=0.0, le=100.0)
    verified_purchase_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    data_source: str = Field(description="database | snapshot")


class FeedbackItem(BaseModel):
    product: str
    rating: float = Field(ge=1.0, le=5.0)
    title: str
    text: str
    sentiment: str = "negative"


class VoCDriver(BaseModel):
    phrase: str
    weight: float
    polarity: str


class AdvisoryTemplate(BaseModel):
    category: str
    title: str
    summary: str
    action: str
    severity: str = "info"
    is_illustrative: bool = True


class VoCResponse(BaseModel):
    store_name: str
    pain_points: List[VoCDriver]
    strengths: List[VoCDriver]
    advisories: List[AdvisoryTemplate]
    recent_negative_feedback: List[FeedbackItem]
    notes: str = "Advisory templates and driver tokens are illustrative; live per-review attribution is available in Sentiment & XAI."


class ProductMetricItem(BaseModel):
    parent_asin: str
    product_title: str
    category: str
    price: float = Field(ge=0.0)
    avg_rating: float = Field(ge=0.0, le=5.0)
    total_reviews: int = Field(ge=0)
    positive_reviews: int = Field(ge=0)
    negative_reviews: int = Field(ge=0)
    positive_pct: float = Field(ge=0.0, le=100.0)
    tier: str = Field(description="hero | standard | at_risk")


class ProductMatrixResponse(BaseModel):
    store_name: str
    hero_products: List[ProductMetricItem]
    at_risk_products: List[ProductMetricItem]
    products: List[ProductMetricItem]
    pagination: PaginationMeta


class BenchmarkRow(BaseModel):
    metric: str
    store_value: float
    platform_avg: float


class PriceTierMetric(BaseModel):
    tier: str
    products: int = Field(ge=0)
    total_reviews: int = Field(ge=0)
    avg_rating: float = Field(ge=0.0, le=5.0)


class BenchmarksResponse(BaseModel):
    store_name: str
    comparison: List[BenchmarkRow]
    price_tiers: List[PriceTierMetric]


class CategorySentimentPoint(BaseModel):
    category: str
    sentiment: str
    review_count: int = Field(ge=0)
    percentage: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class YearlyTrendPoint(BaseModel):
    review_year: int
    category: str
    avg_rating: float = Field(ge=0.0, le=5.0)
    review_count: int = Field(ge=0)


class MacroTrendsResponse(BaseModel):
    category_sentiment: List[CategorySentimentPoint]
    yearly_trends: List[YearlyTrendPoint]
    data_source: str


class TopStoreMetric(BaseModel):
    store_name: str
    sentiment: str
    review_count: int = Field(ge=0)


class AdminOverviewResponse(BaseModel):
    total_reviews: int = Field(ge=0)
    monitored_stores: int = Field(ge=0)
    verified_purchase_pct: float = Field(ge=0.0, le=100.0)
    sentiment_model_classes: List[str]
    category_sentiment: List[CategorySentimentPoint]
    top_stores: List[TopStoreMetric]
    data_source: str
