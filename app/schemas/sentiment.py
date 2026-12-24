"""
Sentiment Analysis & Explainable AI (XAI) Pydantic v2 Schemas.
"""

from typing import Dict, List, Literal

from pydantic import BaseModel, Field, field_validator


class SentimentPreset(BaseModel):
    id: str
    label: str
    text: str


class SentimentAnalyzeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=10000, description="Customer review text to classify.")

    @field_validator("text")
    @classmethod
    def _reject_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Review text cannot be empty or whitespace only.")
        return value.strip()


class XAITokenContribution(BaseModel):
    word: str
    weight: float
    polarity: Literal["positive", "negative"]


class XAISpan(BaseModel):
    text: str
    polarity: Literal["neutral", "positive", "negative"] = "neutral"
    weight: float = 0.0


class SentimentAnalyzeResponse(BaseModel):
    sentiment: str
    confidence: float = Field(ge=0.0, le=1.0)
    estimated_star_band: str
    classes: List[str]
    probabilities: Dict[str, float]
    preprocessed_text: str
    spans: List[XAISpan]
    top_positive: List[XAITokenContribution]
    top_negative: List[XAITokenContribution]
    has_explanation: bool
