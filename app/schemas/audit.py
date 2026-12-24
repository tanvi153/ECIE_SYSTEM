"""
Bulk Review Auditor Pydantic v2 Schemas.
"""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class AuditBatchRequest(BaseModel):
    reviews: List[str] = Field(..., min_length=1, max_length=5000)


class AuditRow(BaseModel):
    row_index: int = Field(ge=0)
    review_text: str
    predicted_sentiment: str
    confidence_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class AuditSummary(BaseModel):
    total_reviews: int = Field(ge=0)
    positive_count: int = Field(ge=0)
    neutral_count: int = Field(ge=0)
    negative_count: int = Field(ge=0)
    positive_pct: float = Field(ge=0.0, le=100.0)
    neutral_pct: float = Field(ge=0.0, le=100.0)
    negative_pct: float = Field(ge=0.0, le=100.0)
    avg_confidence_pct: float = Field(ge=0.0, le=100.0)
    has_neutral: bool = False


class AuditBatchResponse(BaseModel):
    filename: Optional[str] = None
    text_column: str
    available_columns: List[str]
    summary: AuditSummary
    rows: List[AuditRow]
    filter_applied: Literal["all", "positive", "neutral", "negative"] = "all"
    truncated: bool = False
