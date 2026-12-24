"""
Bulk Review Auditor REST API Endpoints (`/api/v1/audit`).

Strictly restricted to `role == 'MERCHANT'`.
"""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response

from app.api.v1.deps import get_app_settings, get_ml_registry, require_merchant
from app.core.config import Settings
from app.db.models import Account
from app.schemas.audit import AuditBatchRequest, AuditBatchResponse
from app.schemas.common import ErrorResponse
from app.services import audit_service
from app.services.ml_registry import MLRegistry

router = APIRouter(
    prefix="/audit",
    tags=["Bulk Audit"],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)


@router.get(
    "/sample",
    response_model=AuditBatchResponse,
    summary="Run audit against the 25 built-in sample customer reviews",
)
def audit_sample_batch(
    sentiment_filter: Literal["all", "positive", "neutral", "negative"] = Query(default="all"),
    _user: Account = Depends(require_merchant),
    registry: MLRegistry = Depends(get_ml_registry),
) -> AuditBatchResponse:
    pipeline = registry.require_sentiment_pipeline()
    result = audit_service.audit_sample_reviews(pipeline, sentiment_filter=sentiment_filter)
    return AuditBatchResponse(**result)


@router.post(
    "/batch",
    response_model=AuditBatchResponse,
    summary="Run batch sentiment audit on a JSON array of reviews",
)
def audit_json_batch(
    payload: AuditBatchRequest,
    sentiment_filter: Literal["all", "positive", "neutral", "negative"] = Query(default="all"),
    _user: Account = Depends(require_merchant),
    registry: MLRegistry = Depends(get_ml_registry),
    settings: Settings = Depends(get_app_settings),
) -> AuditBatchResponse:
    pipeline = registry.require_sentiment_pipeline()
    result = audit_service.audit_json_reviews(
        payload.reviews,
        pipeline,
        sentiment_filter=sentiment_filter,
        max_rows=settings.max_batch_rows,
    )
    return AuditBatchResponse(**result)


@router.post(
    "/upload",
    response_model=AuditBatchResponse,
    summary="Upload a CSV, TSV, or XLSX file for batch sentiment auditing",
)
async def audit_file_upload(
    file: UploadFile = File(...),
    text_column: Optional[str] = Form(default=None),
    sentiment_filter: Literal["all", "positive", "neutral", "negative"] = Form(default="all"),
    _user: Account = Depends(require_merchant),
    registry: MLRegistry = Depends(get_ml_registry),
    settings: Settings = Depends(get_app_settings),
) -> AuditBatchResponse:
    pipeline = registry.require_sentiment_pipeline()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    raw_bytes = await file.read(max_bytes + 1)
    result = audit_service.audit_uploaded_file(
        raw_bytes,
        file.filename,
        pipeline,
        text_column=text_column,
        sentiment_filter=sentiment_filter,
        max_upload_mb=settings.max_upload_mb,
        max_rows=settings.max_batch_rows,
    )
    return AuditBatchResponse(**result)


@router.post(
    "/export",
    summary="Export audited sentiment results as a downloadable formula-safe CSV",
)
def export_audit_csv(
    payload: AuditBatchRequest,
    _user: Account = Depends(require_merchant),
    registry: MLRegistry = Depends(get_ml_registry),
    settings: Settings = Depends(get_app_settings),
) -> Response:
    pipeline = registry.require_sentiment_pipeline()
    csv_text = audit_service.export_reviews_csv(
        payload.reviews,
        pipeline,
        max_rows=settings.max_batch_rows,
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ecie_sentiment_audit_results.csv"'},
    )
