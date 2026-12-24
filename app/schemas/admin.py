"""
Pydantic v2 Schemas for the Platform Administrator Portal (`/api/v1/admin`).
"""

from typing import List

from pydantic import BaseModel, Field

from app.schemas.analytics import (
    BenchmarksResponse,
    CategorySentimentPoint,
    DashboardKPIs,
    PriceTierMetric,
    ProductMetricItem,
    YearlyTrendPoint,
)


class BrandPerformanceRow(BaseModel):
    store_id: int
    store_name: str
    total_products: int = Field(ge=0)
    total_reviews: int = Field(ge=0)
    avg_rating: float = Field(ge=0.0, le=5.0)
    positive_reviews: int = Field(ge=0)
    negative_reviews: int = Field(ge=0)
    net_sentiment_score: float = Field(ge=-100.0, le=100.0)
    positive_pct: float = Field(ge=0.0, le=100.0)


class AdminDashboardResponse(BaseModel):
    total_monitored_stores: int = Field(ge=0)
    total_reviews: int = Field(ge=0)
    total_monitored_products: int = Field(ge=0)
    overall_avg_rating: float = Field(ge=0.0, le=5.0)
    overall_nss: float = Field(ge=-100.0, le=100.0)
    verified_purchase_pct: float = Field(ge=0.0, le=100.0)
    brand_performance: List[BrandPerformanceRow]
    top_brands: List[BrandPerformanceRow]
    underperforming_brands: List[BrandPerformanceRow]
    category_sentiment: List[CategorySentimentPoint]
    category_ratings: List[dict]
    yearly_trends: List[YearlyTrendPoint]
    data_source: str = "snapshot"


class AdminStoreDetailResponse(BaseModel):
    kpis: DashboardKPIs
    benchmarks: BenchmarksResponse
    hero_products: List[ProductMetricItem]
    at_risk_products: List[ProductMetricItem]
    total_products: int = Field(ge=0)


class AdminStoreCompareResponse(BaseModel):
    stores: List[BrandPerformanceRow]
    price_tier_breakdown: dict


class CategoryHealthRow(BaseModel):
    category: str
    total_products: int = Field(ge=0)
    total_reviews: int = Field(ge=0)
    avg_rating: float = Field(ge=0.0, le=5.0)
    hero_count: int = Field(ge=0)
    standard_count: int = Field(ge=0)
    at_risk_count: int = Field(ge=0)


class CatalogIntelligenceResponse(BaseModel):
    total_products: int = Field(ge=0)
    hero_count: int = Field(ge=0)
    standard_count: int = Field(ge=0)
    at_risk_count: int = Field(ge=0)
    categories: List[CategoryHealthRow]
    price_tiers: List[PriceTierMetric]
    top_hero_products: List[ProductMetricItem]
    top_at_risk_products: List[ProductMetricItem]
