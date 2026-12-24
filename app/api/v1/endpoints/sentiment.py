"""
Sentiment Analysis & XAI REST API Endpoints (`/api/v1/sentiment`).
"""

from typing import List

from fastapi import APIRouter, Depends

from app.api.v1.deps import get_ml_registry, require_merchant
from app.db.models import Account
from app.schemas.common import ErrorResponse
from app.schemas.sentiment import (
    SentimentAnalyzeRequest,
    SentimentAnalyzeResponse,
    SentimentPreset,
)
from app.services import sentiment_service
from app.services.ml_registry import MLRegistry

router = APIRouter(
    prefix="/sentiment",
    tags=["Sentiment & XAI"],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)


@router.get(
    "/presets",
    response_model=List[SentimentPreset],
    summary="Get demonstration preset customer reviews",
)
def get_presets(
    _user: Account = Depends(require_merchant),
) -> List[SentimentPreset]:
    return [SentimentPreset(**item) for item in sentiment_service.get_presets()]


@router.post(
    "/analyze",
    response_model=SentimentAnalyzeResponse,
    summary="Analyze review sentiment and return structured XAI token attribution",
)
def analyze_review(
    payload: SentimentAnalyzeRequest,
    _user: Account = Depends(require_merchant),
    registry: MLRegistry = Depends(get_ml_registry),
) -> SentimentAnalyzeResponse:
    pipeline = registry.require_sentiment_pipeline()
    result = sentiment_service.analyze_review(payload.text, pipeline)
    return SentimentAnalyzeResponse(**result)
