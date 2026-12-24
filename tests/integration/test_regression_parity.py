"""
Phase 9 Regression & End-to-End Integration Tests.

Compares the migrated FastAPI backend services directly against the original
`src/` modules (`predict_sentiment`, `recommend`, `expand_contractions`), verifies
architectural boundaries, and exercises error-handling edge cases.
"""

import io
from pathlib import Path
import re

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.deps import get_db
from app.core.config import PROJECT_ROOT, Settings, get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models import MerchantAccount, Store
from app.main import create_app
from app.services import recommender_service, sentiment_service
from app.services.ml_registry import MLRegistry
from app.utils.text_preprocessing import expand_contractions as app_expand_contractions
from src.models.predict import predict_sentiment as legacy_predict_sentiment
from src.recommender import recommend as legacy_recommend
from src.train_sentiment import expand_contractions as legacy_expand_contractions


@pytest.fixture(scope="module")
def registry():
    reg = MLRegistry(get_settings())
    reg.load_all()
    yield reg
    reg.clear()


@pytest.fixture()
def e2e_client():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fks(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with factory() as seed:
        seed.add_all([Store(store_id=1, store_name="Anker Direct"), Store(store_id=2, store_name="Sony Official")])
        seed.add_all([
            MerchantAccount(
                username="qa_merchant",
                email="qa@ecie.test",
                full_name="QA Merchant",
                password_hash=hash_password("QaPass#123"),
                role="merchant",
                store_id=1,
            ),
            MerchantAccount(
                username="qa_admin",
                email="qa_admin@ecie.test",
                full_name="QA Admin",
                password_hash=hash_password("QaAdmin#123"),
                role="admin",
                store_id=None,
            ),
        ])
        seed.commit()

    settings = Settings(
        app_env="testing",
        debug=False,
        analytics_data_mode="snapshot",
        database_url_override="sqlite:///:memory:",
        cookie_secure=False,
        rate_limit_enabled=True,
        login_rate_limit_per_min=20,
        api_rate_limit_per_min=5,
        max_upload_mb=1,
    )
    app = create_app(settings=settings)

    def _override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def test_contraction_expansion_regression_parity():
    samples = [
        "I won't accept this&#39; <br/> garbage!",
        "Can't believe they didn't ship it — we're upset.",
        "You won’t regret it, it’s rock-solid &amp; durable!",
        "   ",
        "",
        "Let's test shan't and I've and I'd and I'll and I'm.",
    ]
    for raw in samples:
        assert app_expand_contractions(raw) == legacy_expand_contractions(raw)


def test_sentiment_regression_parity_against_legacy_predict(registry: MLRegistry):
    pipeline = registry.require_sentiment_pipeline()
    samples = [
        "Outstanding wireless headphones, battery lasts forever and sound is crystal clear!",
        "Completely defective junk. Broke on the first day, terrible quality.",
        "I didn&#39;t like the strap at all.<br/>Waste of money.",
        "It's great! We're very happy with this purchase.",
    ]
    for text in samples:
        legacy = legacy_predict_sentiment(text)
        migrated = sentiment_service.analyze_review(text, pipeline)
        assert migrated["sentiment"] == legacy["sentiment"]
        assert migrated["confidence"] == pytest.approx(legacy["confidence"], abs=1e-4)
        for cls, prob in legacy["probabilities"].items():
            assert migrated["probabilities"][cls] == pytest.approx(prob, abs=1e-4)


def test_recommender_regression_parity_against_legacy(registry: MLRegistry):
    bundle, df, asin_map = registry.require_recommender()

    # 1. Free-text query parity (semantic mode, min_rating=1.0)
    legacy_text = legacy_recommend("Countertop Ice Maker Machine", n=5)
    migrated_text = recommender_service.query_recommendations(
        bundle,
        df,
        asin_map,
        mode="text",
        query="Countertop Ice Maker Machine",
        ranking="semantic",
        min_rating=1.0,
        top_n=5,
    )["recommendations"]
    assert [r["parent_asin"] for r in migrated_text] == [r["parent_asin"] for r in legacy_text]
    for m_item, l_item in zip(migrated_text, legacy_text):
        assert m_item["similarity_score"] == pytest.approx(l_item["similarity_score"], abs=1e-4)

    # 2. ASIN lookup parity
    sample_asin = str(df.iloc[0]["parent_asin"])
    legacy_asin = legacy_recommend(sample_asin, n=5)
    migrated_asin = recommender_service.query_recommendations(
        bundle,
        df,
        asin_map,
        mode="asin",
        query=sample_asin,
        ranking="semantic",
        min_rating=1.0,
        top_n=5,
    )["recommendations"]
    assert [r["parent_asin"] for r in migrated_asin] == [r["parent_asin"] for r in legacy_asin]


def test_no_streamlit_imports_in_new_backend_and_no_innerhtml_in_js():
    app_dir = PROJECT_ROOT / "app"
    st_pattern = re.compile(r"^\s*(import|from)\s+streamlit\b", re.MULTILINE)
    for py_file in app_dir.rglob("*.py"):
        if py_file.name == "streamlit_app.py":
            continue
        assert not st_pattern.search(py_file.read_text(encoding="utf-8")), f"Streamlit leak in {py_file}"

    js_dir = app_dir / "static" / "js"
    for js_file in js_dir.rglob("*.js"):
        assert not re.search(r"\.innerHTML\b", js_file.read_text(encoding="utf-8")), f"Unsafe innerHTML in {js_file}"


def test_e2e_upload_export_and_error_edge_cases(e2e_client: TestClient):
    # Admin checking unknown store_id -> 404
    assert e2e_client.post(
        "/api/v1/auth/login", json={"identifier": "qa_admin", "password": "QaAdmin#123"}
    ).status_code == 200
    assert e2e_client.get("/api/v1/analytics/dashboard?store_id=999999").status_code == 404

    # Merchant upload CSV, XLSX, bad column, bad extension, oversized, formula-safe export
    e2e_client.post("/api/v1/auth/logout")
    assert e2e_client.post(
        "/api/v1/auth/login", json={"identifier": "qa_merchant", "password": "QaPass#123"}
    ).status_code == 200

    # Valid CSV upload
    csv_buf = io.BytesIO(b"id,review_body\n1,Awesome quality\n2,Broken junk\n")
    up = e2e_client.post(
        "/api/v1/audit/upload",
        files={"file": ("batch.csv", csv_buf, "text/csv")},
        data={"sentiment_filter": "all"},
    )
    assert up.status_code == 200
    assert up.json()["text_column"] == "review_body"
    assert up.json()["summary"]["total_reviews"] == 2

    # Missing requested column -> 422
    csv_buf2 = io.BytesIO(b"id,review_body\n1,Awesome\n")
    bad_col = e2e_client.post(
        "/api/v1/audit/upload",
        files={"file": ("batch.csv", csv_buf2, "text/csv")},
        data={"text_column": "missing_col"},
    )
    assert bad_col.status_code == 422

    # Unsupported extension -> 422
    bad_ext = e2e_client.post(
        "/api/v1/audit/upload",
        files={"file": ("notes.pdf", io.BytesIO(b"%PDF-1.4"), "application/pdf")},
    )
    assert bad_ext.status_code == 422

    # Oversized upload (> 1 MB test cap) -> 413
    big = e2e_client.post(
        "/api/v1/audit/upload",
        files={"file": ("huge.csv", io.BytesIO(b"x" * (1024 * 1024 + 10)), "text/csv")},
    )
    assert big.status_code == 413

    # Export formula-safe CSV
    exp = e2e_client.post(
        "/api/v1/audit/export",
        json={"reviews": ["=HYPERLINK('http://evil') great item", "Terrible quality"]},
    )
    assert exp.status_code == 200
    assert "attachment" in exp.headers.get("content-disposition", "")
    assert "'=HYPERLINK" in exp.text


def test_e2e_inference_rate_limit(e2e_client: TestClient):
    assert e2e_client.post(
        "/api/v1/auth/login", json={"identifier": "qa_merchant", "password": "QaPass#123"}
    ).status_code == 200
    for _ in range(5):
        r = e2e_client.post("/api/v1/sentiment/analyze", json={"text": "Nice headphones"})
        assert r.status_code == 200
    throttled = e2e_client.post("/api/v1/sentiment/analyze", json={"text": "Nice headphones"})
    assert throttled.status_code == 429
    assert throttled.json()["error"]["code"] == "rate_limited"
