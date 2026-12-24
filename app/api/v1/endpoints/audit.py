"""
Bulk Review Auditor REST API Contracts (`/api/v1/audit`).

Protected by merchant/admin authentication. Business logic migrates in Phase 6.
"""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from app.api.v1.deps import get_current_user
from app.core.exceptions import NotImplementedFeatureError
from app.db.models import MerchantAccount
from app.schemas.audit import AuditBatchRequest, AuditBatchResponse
from app.schemas.common import ErrorResponse

router = APIRouter(
    prefix="/audit",
    tags=["Bulk Audit"],
    responses={401: {"model": ErrorResponse}},
)


@router.get(
    "/sample",
    response_model=AuditBatchResponse,
    summary="Run audit against the 25 built-in sample customer reviews",
)
def audit_sample_batch(
    sentiment_filter: Literal["all", "positive", "neutral", "negative"] = Query(default="all"),
    _user: MerchantAccount = Depends(get_current_user),
) -> AuditBatchResponse:
    raise NotImplementedFeatureError(
        "Sample bulk audit logic will be migrated in Phase 6.",
        details={"endpoint": "audit.sample", "filter": sentiment_filter},
    )


@router.post(
    "/batch",
    response_model=AuditBatchResponse,
    summary="Run batch sentiment audit on a JSON array of reviews",
)
def audit_json_batch(
    payload: AuditBatchRequest,
    sentiment_filter: Literal["all", "positive", "neutral", "negative"] = Query(default="all"),
    _user: MerchantAccount = Depends(get_current_user),
) -> AuditBatchResponse:
    raise NotImplementedFeatureError(
        "Batch JSON audit logic will be migrated in Phase 6.",
        details={"endpoint": "audit.batch", "count": len(payload.reviews), "filter": sentiment_filter},
    )


@router.post(
    "/upload",
    response_model=AuditBatchResponse,
    summary="Upload a CSV, TSV, or XLSX file for batch sentiment auditing",
)
def audit_file_upload(
    file: UploadFile = File(...),
    text_column: Optional[str] = Form(default=None),
    sentiment_filter: Literal["all", "positive", "neutral", "negative"] = Form(default="all"),
    _user: MerchantAccount = Depends(get_current_user),
) -> AuditBatchResponse:
    raise NotImplementedFeatureError(
        "File upload audit logic will be migrated in Phase 6.",
        details={
            "endpoint": "audit.upload",
            "filename": file.filename,
            "text_column": text_column,
            "filter": sentiment_filter,
        },
    )


@router.post(
    "/export",
    summary="Export audited sentiment results as a downloadable CSV",
)
def export_audit_csv(
    payload: AuditBatchRequest,
    _user: MerchantAccount = Depends(get_current_user),
):
    raise NotImplementedFeatureError(
        "CSV audit export logic will be migrated in Phase 6.",
        details={"endpoint": "audit.export", "count": len(payload.reviews)},
    )
