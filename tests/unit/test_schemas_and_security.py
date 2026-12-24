"""
Phase 9 Unit Tests: Pydantic v2 Schemas, Security Helpers, File Guard & Redirect Safety.
"""

import pytest
from pydantic import ValidationError

from app.core.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.schemas.auth import ChangePasswordRequest, LoginRequest
from app.schemas.common import PaginationMeta
from app.schemas.recommendation import RecommendationQueryRequest
from app.schemas.sentiment import SentimentAnalyzeRequest
from app.utils.file_validation import detect_text_column, sanitize_csv_cell
from app.web.routes import safe_next_path


def test_password_hashing_and_verification():
    h1 = hash_password("MySecurePass#1")
    h2 = hash_password("MySecurePass#1")
    assert h1 != h2  # unique random salt each call
    assert verify_password("MySecurePass#1", h1) is True
    assert verify_password("WrongPass#1", h1) is False
    assert verify_password("", h1) is False
    assert verify_password("MySecurePass#1", "not-a-valid-hash") is False

    with pytest.raises(ValueError):
        hash_password("")
    with pytest.raises(ValueError):
        hash_password("a" * 73)


def test_session_token_generation_and_hashing():
    t1 = generate_session_token()
    t2 = generate_session_token()
    assert t1 != t2 and len(t1) >= 40
    assert hash_session_token(t1) == hash_session_token(t1)
    assert len(hash_session_token(t1)) == 64
    assert hash_session_token(t1) != t1


def test_pydantic_schema_boundaries():
    assert LoginRequest(identifier="  merchant1 ", password="secret").identifier == "merchant1"
    with pytest.raises(ValidationError):
        LoginRequest(identifier=" ", password="secret")

    with pytest.raises(ValidationError):
        ChangePasswordRequest(current_password="old", new_password="short")
    with pytest.raises(ValidationError):
        ChangePasswordRequest(current_password="old", new_password="é" * 40)  # >72 UTF-8 bytes

    with pytest.raises(ValidationError):
        SentimentAnalyzeRequest(text="   \n\t  ")

    with pytest.raises(ValidationError):
        RecommendationQueryRequest(query="ice", top_n=0)
    with pytest.raises(ValidationError):
        RecommendationQueryRequest(query="ice", min_rating=0.5)

    meta = PaginationMeta.build(page=2, page_size=10, total_items=25)
    assert meta.total_pages == 3
    assert PaginationMeta.build(page=1, page_size=10, total_items=0).total_pages == 0


def test_safe_next_path_blocks_open_redirects():
    assert safe_next_path("/dashboard") == "/dashboard"
    assert safe_next_path("/reviews/analyze") == "/reviews/analyze"
    assert safe_next_path("//evil.com") == ""
    assert safe_next_path("https://evil.com/dashboard") == ""
    assert safe_next_path("/\\evil.com") == ""
    assert safe_next_path("") == ""
    assert safe_next_path(None) == ""


def test_file_validation_and_csv_neutralization():
    assert detect_text_column(["id", "sku", "product_review"]) == "product_review"
    assert detect_text_column(["col_a", "col_b"]) == "col_a"
    for payload in ("=1+1", "+SUM(A1)", "-2+3", "@cmd", "\tformula", "\rformula"):
        assert sanitize_csv_cell(payload).startswith("'")
    assert sanitize_csv_cell("Normal product review") == "Normal product review"
    assert sanitize_csv_cell(42) == 42
