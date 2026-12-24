"""
Sentiment Analysis & XAI REST API Contracts (`/api/v1/sentiment`).

Protected by merchant/admin authentication. Business logic migrates in Phase 6.
"""

from typing import List

from fastapi import APIRouter, Depends

from app.api.v1.deps import get_current_user
from app.core.exceptions import NotImplementedFeatureError
from app.db.models import MerchantAccount
from app.schemas.common import ErrorResponse
from app.schemas.sentiment import (
    SentimentAnalyzeRequest,
    SentimentAnalyzeResponse,
    SentimentPreset,
)

router = APIRouter(
    prefix="/sentiment",
    tags=["Sentiment & XAI"],
    responses={401: {"model": ErrorResponse}},
)


@router.get(
    "/presets",
    response_model=List[SentimentPreset],
    summary="Get demonstration preset customer reviews",
)
def get_presets(
    _user: MerchantAccount = Depends(get_current_user),
) -> List[SentimentPreset]:
    raise NotImplementedFeatureError(
        "Sentiment preset catalog will be migrated in Phase 6.",
        details={"endpoint": "sentiment.presets"},
    )


@router.post(
    "/analyze",
    response_model=SentimentAnalyzeResponse,
    summary="Analyze review sentiment and return structured XAI token attribution",
)
def analyze_review(
    payload: SentimentAnalyzeRequest,
    _user: MerchantAccount = Depends(get_current_user),
) -> SentimentAnalyzeResponse:
    raise NotImplementedFeatureError(
        "Sentiment & XAI inference logic will be migrated in Phase 6.",
        details={"endpoint": "sentiment.analyze", "text_length": len(payload.text)},
    )
