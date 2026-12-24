"""
Phase 6 Unit & Parity Tests for Migrated Business Logic Services.

Verifies feature parity with the original Streamlit logic without importing Streamlit.
"""

import io

import pandas as pd
import pytest

from app.core.config import get_settings
from app.core.exceptions import AppException, ValidationAppError
from app.services import (
    analytics_service,
    audit_service,
    recommender_service,
    sentiment_service,
)
from app.services.ml_registry import MLRegistry
from app.utils.file_validation import detect_text_column, sanitize_csv_cell
from app.utils.text_preprocessing import clean_text_for_inference


@pytest.fixture(scope="module")
def registry():
    reg = MLRegistry(get_settings())
    reg.load_all()
    yield reg
    reg.clear()


def test_text_preprocessing_lightweight_parity():
    assert clean_text_for_inference("I won't buy this&#39; <br/> garbage") == "i will not buy this' garbage"


def test_sentiment_presets_and_structured_xai_spans(registry: MLRegistry):
    presets = sentiment_service.get_presets()
    assert len(presets) == 4
    pipeline = registry.require_sentiment_pipeline()

    res = sentiment_service.analyze_review(
        "Outstanding headphones, crystal clear sound and phenomenal battery!",
        pipeline,
    )
    assert res["sentiment"] == "positive"
    assert 0.0 <= res["confidence"] <= 1.0
    assert sum(res["probabilities"].values()) == pytest.approx(1.0, abs=1e-4)
    assert isinstance(res["spans"], list) and len(res["spans"]) > 0
    assert "".join(span["text"] for span in res["spans"]) == res["preprocessed_text"]
    # API never emits raw HTML markup inside span metadata
    assert all("<span" not in span["text"] for span in res["spans"])

    neg = sentiment_service.analyze_review(
        "Completely defective garbage. Broke on day one, terrible quality.",
        pipeline,
    )
    assert neg["sentiment"] == "negative"
    assert len(neg["top_negative"]) > 0


def test_audit_service_sample_upload_and_safe_csv_export(registry: MLRegistry):
    pipeline = registry.require_sentiment_pipeline()

    sample = audit_service.audit_sample_reviews(pipeline)
    assert sample["summary"]["total_reviews"] == 25
    assert sample["summary"]["positive_count"] + sample["summary"]["neutral_count"] + sample["summary"]["negative_count"] == 25

    filtered = audit_service.audit_sample_reviews(pipeline, sentiment_filter="negative")
    assert all(r["predicted_sentiment"].lower() == "negative" for r in filtered["rows"])

    # CSV upload with auto-detected column
    csv_bytes = b"id,customer_comment\n1,Great sound quality\n2,Broken and defective\n"
    uploaded = audit_service.audit_uploaded_file(csv_bytes, "reviews.csv", pipeline)
    assert uploaded["text_column"] == "customer_comment"
    assert uploaded["summary"]["total_reviews"] == 2

    # TSV upload
    tsv_bytes = b"id\tfeedback\n1\tLoved it\n"
    tsv_res = audit_service.audit_uploaded_file(tsv_bytes, "reviews.tsv", pipeline)
    assert tsv_res["summary"]["total_reviews"] == 1

    # XLSX upload
    buf = io.BytesIO()
    pd.DataFrame({"review": ["Amazing product", "Terrible waste"]}).to_excel(buf, index=False)
    xlsx_res = audit_service.audit_uploaded_file(buf.getvalue(), "reviews.xlsx", pipeline)
    assert xlsx_res["summary"]["total_reviews"] == 2

    # Unsupported extension and oversized file rejected
    with pytest.raises(ValidationAppError):
        audit_service.audit_uploaded_file(b"data", "notes.txt", pipeline)
    with pytest.raises(AppException) as exc_info:
        audit_service.audit_uploaded_file(b"a" * (2 * 1024 * 1024), "big.csv", pipeline, max_upload_mb=1)
    assert exc_info.value.status_code == 413

    # Formula injection neutralized in exported CSV
    csv_export = audit_service.export_reviews_csv(["=SUM(1,2) great item"], pipeline)
    assert "'=SUM(1,2) great item" in csv_export
    assert sanitize_csv_cell("=cmd|' /C calc'!A0").startswith("'")
    assert detect_text_column(["id", "body_text"]) == "body_text"


def test_recommender_service_smart_vs_semantic_and_catalog(registry: MLRegistry):
    bundle, df, asin_map = registry.require_recommender()
    assert len(df) == 60000

    catalog = recommender_service.list_catalog(df, search="Ice Maker", page=1, page_size=10)
    assert catalog["pagination"]["total_items"] > 0
    assert len(catalog["items"]) <= 10

    smart = recommender_service.query_recommendations(
        bundle, df, asin_map, mode="text", query="Countertop Ice Maker", ranking="smart", min_rating=3.0, top_n=5
    )
    assert len(smart["recommendations"]) == 5
    assert all(r["avg_rating"] >= 3.0 for r in smart["recommendations"])

    # ASIN mode excludes target itself
    sample_asin = str(df.iloc[0]["parent_asin"])
    by_asin = recommender_service.query_recommendations(
        bundle, df, asin_map, mode="asin", query=sample_asin, ranking="semantic", min_rating=1.0, top_n=5
    )
    assert by_asin["target_product"]["parent_asin"] == sample_asin
    assert all(r["parent_asin"] != sample_asin for r in by_asin["recommendations"])

    # Out-of-vocabulary & unknown ASIN handled gracefully
    oov = recommender_service.query_recommendations(
        bundle, df, asin_map, mode="text", query="zzzzqqqqxxxx", ranking="smart", min_rating=3.0, top_n=5
    )
    assert oov["recommendations"] == [] and oov["message"]

    missing = recommender_service.query_recommendations(
        bundle, df, asin_map, mode="asin", query="NONEXISTENT_999", ranking="smart", min_rating=3.0, top_n=5
    )
    assert missing["recommendations"] == [] and missing["message"]


def test_analytics_service_parity(registry: MLRegistry):
    seller_df = registry.get_seller_catalog_df()
    pbi_df = registry.get_powerbi_master_df()
    feedback = registry.get_seller_feedback()

    kpis = analytics_service.get_dashboard_kpis(seller_df, pbi_df, store_id=1)
    assert kpis["store_name"] == "Anker Direct"
    assert kpis["total_reviews"] == kpis["positive_reviews"] + kpis["negative_reviews"] + kpis["neutral_reviews"]
    assert -100.0 <= kpis["net_sentiment_score"] <= 100.0

    voc = analytics_service.get_voice_of_customer(seller_df, feedback, store_id=1, limit=4)
    assert all(adv["is_illustrative"] for adv in voc["advisories"])
    assert len(voc["recent_negative_feedback"]) == 4

    matrix = analytics_service.get_products_matrix(seller_df, store_id=1, tier="hero", page=1, page_size=5)
    assert all(p["avg_rating"] >= 3.8 for p in matrix["products"])

    benchmarks = analytics_service.get_benchmarks(seller_df, store_id=1)
    assert len(benchmarks["comparison"]) == 2
    assert len(benchmarks["price_tiers"]) == 4

    trends = analytics_service.get_macro_trends(pbi_df, year_from=2020, year_to=2023)
    assert all(2020 <= pt["review_year"] <= 2023 for pt in trends["yearly_trends"])

    stores = analytics_service.list_monitored_stores(seller_df)
    assert len(stores) == 25

    overview = analytics_service.get_admin_overview(
        seller_df, pbi_df, sentiment_classes=registry.get_sentiment_classes()
    )
    assert overview["monitored_stores"] == 25
    assert overview["total_reviews"] > 3_000_000
    assert len(overview["top_stores"]) > 0
