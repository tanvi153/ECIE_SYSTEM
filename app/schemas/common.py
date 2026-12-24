"""
Common Pydantic v2 Schemas (Errors, Pagination, Health, Generic Messages).
"""

from math import ceil
from typing import Any, Dict, Generic, List, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Optional[Any] = None
    request_id: Optional[str] = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class MessageResponse(BaseModel):
    message: str


class PaginationMeta(BaseModel):
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=200)
    total_items: int = Field(ge=0)
    total_pages: int = Field(ge=0)

    @classmethod
    def build(cls, *, page: int, page_size: int, total_items: int) -> "PaginationMeta":
        total_pages = ceil(total_items / page_size) if total_items > 0 else 0
        return cls(page=page, page_size=page_size, total_items=total_items, total_pages=total_pages)


class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    pagination: PaginationMeta


class HealthResponse(BaseModel):
    status: str
    service: Optional[str] = None
    version: Optional[str] = None
    environment: Optional[str] = None
    timestamp: Optional[str] = None


class ReadinessResponse(BaseModel):
    status: str
    mode: str
    checks: Dict[str, Dict[str, Any]]
    timestamp: str
