"""
File Upload Validation & Safe CSV Export Utilities.
"""

from pathlib import Path
from typing import Iterable, List, Optional

from app.core.exceptions import AppException, ValidationAppError

ALLOWED_UPLOAD_EXTENSIONS = {".csv", ".tsv", ".xlsx"}
TEXT_COLUMN_KEYWORDS = ("review", "text", "comment", "desc", "feedback", "body")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def validate_upload_metadata(
    filename: Optional[str],
    size_bytes: int,
    *,
    max_upload_mb: int = 10,
) -> str:
    """Validates filename extension and byte size; returns normalized lowercase extension."""
    if not filename:
        raise ValidationAppError("Uploaded file must have a valid filename.")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValidationAppError(
            f"Unsupported file type '{ext or 'none'}'. Allowed types: .csv, .tsv, .xlsx."
        )
    max_bytes = max_upload_mb * 1024 * 1024
    if size_bytes == 0:
        raise ValidationAppError("Uploaded file is empty.")
    if size_bytes > max_bytes:
        raise AppException(
            f"Uploaded file exceeds the maximum allowed size of {max_upload_mb} MB.",
            status_code=413,
            code="payload_too_large",
        )
    return ext


def detect_text_column(columns: Iterable[str], requested: Optional[str] = None) -> str:
    """Selects requested column if present, otherwise auto-detects review text column."""
    col_list: List[str] = [str(c) for c in columns]
    if not col_list:
        raise ValidationAppError("Dataset contains no columns.")
    if requested is not None:
        if requested not in col_list:
            raise ValidationAppError(
                f"Requested column '{requested}' not found.",
                details={"available_columns": col_list},
            )
        return requested
    for col in col_list:
        lower = col.lower()
        if any(keyword in lower for keyword in TEXT_COLUMN_KEYWORDS):
            return col
    return col_list[0]


def sanitize_csv_cell(value: object) -> object:
    """Neutralizes spreadsheet formula injection in exported CSV text cells."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return f"'{value}"
    return value
