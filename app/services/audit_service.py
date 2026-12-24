"""
Bulk Review Auditor Service.

Supports the 25 built-in demo reviews, JSON batch inference, CSV/TSV/XLSX file
parsing, auto text-column detection, vectorized prediction, filtering, and
formula-safe CSV export.
"""

import io
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from app.core.exceptions import ValidationAppError
from app.utils.file_validation import (
    detect_text_column,
    sanitize_csv_cell,
    validate_upload_metadata,
)
from app.utils.text_preprocessing import clean_text_for_inference

SAMPLE_BATCH_REVIEWS: List[str] = [
    "Incredible sound quality and ultra-comfortable ear pads. Worth every penny!",
    "Defective right out of the box. Stopped turning on after 2 hours. Returning.",
    "Very fast shipping. The product matches the description exactly.",
    "Terrible customer service. Refused my replacement request for broken parts.",
    "Build quality is solid and battery easily lasts 3 full days. Highly recommended.",
    "The zipper broke instantly and the material feels cheap and flimsy.",
    "Exceeded all my expectations. Beautiful design and crisp performance.",
    "Horrible static noise in the left earbud. Completely unusable.",
    "Great value for money. Does the job without any fuss.",
    "Do not waste your money on this junk. Broke within 3 days.",
    "Super lightweight and portable. Perfect for travel and daily commute.",
    "Screen flickers constantly and customer support was completely unhelpful.",
    "Loved the packaging and overall finish. Would buy again as a gift.",
    "Poor quality stitching, began coming undone after one gentle wash.",
    "The best purchase I made this year. Flawless functionality.",
    "Overheats after 15 minutes of normal use. Very disappointing.",
    "Sleek look, responsive touch controls, and clean audio.",
    "Cheap plastic feel and missing half the screws in the box.",
    "Surprisingly good bass and stays securely in ear while running.",
    "Faulty battery life. Drains from 100% to 0% in under 30 minutes.",
    "Sturdy aluminum construction and very satisfying tactile feedback.",
    "Completely useless. Does not connect to Wi-Fi at all.",
    "Clear setup instructions and worked flawlessly on the first try.",
    "Fell apart after two weeks of normal use. Absolute waste of money.",
    "Five stars! Excellent craftsmanship and speedy delivery.",
]


def _run_dataframe_audit(
    df: pd.DataFrame,
    *,
    pipeline: Any,
    text_column: Optional[str] = None,
    sentiment_filter: str = "all",
    filename: Optional[str] = None,
    max_rows: int = 50000,
) -> tuple[Dict[str, Any], pd.DataFrame]:
    if df.empty:
        raise ValidationAppError("Uploaded dataset contains 0 rows.")

    chosen_col = detect_text_column(df.columns, requested=text_column)
    truncated = len(df) > max_rows
    work_df = df.head(max_rows).copy()

    cleaned_batch = work_df[chosen_col].fillna("").astype(str).apply(clean_text_for_inference)
    chunk_size = 1000
    preds_all: List[str] = []
    confs_all: List[float] = []
    has_proba = hasattr(pipeline, "predict_proba")
    classes = [str(c) for c in getattr(pipeline, "classes_", [])]

    for start in range(0, len(cleaned_batch), chunk_size):
        chunk = cleaned_batch.iloc[start:start + chunk_size]
        if has_proba and classes:
            # Single TF-IDF transform per chunk (saves ~50% CPU and peak RAM vs predict + predict_proba)
            probs = pipeline.predict_proba(chunk)
            best_idx = np.argmax(probs, axis=1)
            preds_all.extend(classes[i] for i in best_idx)
            confs_all.extend(np.round(probs[np.arange(len(best_idx)), best_idx] * 100.0, 1).tolist())
        else:
            chunk_preds = pipeline.predict(chunk)
            preds_all.extend(str(p) for p in chunk_preds)
            confs_all.extend([float("nan")] * len(chunk_preds))

    work_df["Predicted_Sentiment"] = preds_all
    work_df["Confidence (%)"] = confs_all

    sentiments_lower = work_df["Predicted_Sentiment"].astype(str).str.lower()
    counts = sentiments_lower.value_counts()
    pos_count = int(counts.get("positive", 0))
    neu_count = int(counts.get("neutral", 0))
    neg_count = int(counts.get("negative", 0))
    total_count = len(work_df)

    classes_lower = [str(c).lower() for c in getattr(pipeline, "classes_", [])]
    has_neutral = neu_count > 0 or ("neutral" in classes_lower)
    avg_conf = (
        round(float(work_df["Confidence (%)"].dropna().mean()), 1)
        if work_df["Confidence (%)"].notna().any()
        else 0.0
    )

    summary = {
        "total_reviews": total_count,
        "positive_count": pos_count,
        "neutral_count": neu_count,
        "negative_count": neg_count,
        "positive_pct": round((pos_count / total_count) * 100.0, 1) if total_count else 0.0,
        "neutral_pct": round((neu_count / total_count) * 100.0, 1) if total_count else 0.0,
        "negative_pct": round((neg_count / total_count) * 100.0, 1) if total_count else 0.0,
        "avg_confidence_pct": avg_conf,
        "has_neutral": has_neutral,
    }

    filtered_df = work_df
    if sentiment_filter in ("positive", "neutral", "negative"):
        filtered_df = work_df[sentiments_lower == sentiment_filter]

    rows = []
    for idx, row in filtered_df.iterrows():
        conf_val = row["Confidence (%)"]
        rows.append({
            "row_index": int(idx) if isinstance(idx, (int, np.integer)) else len(rows),
            "review_text": str(row[chosen_col]) if pd.notna(row[chosen_col]) else "",
            "predicted_sentiment": str(row["Predicted_Sentiment"]),
            "confidence_pct": float(conf_val) if pd.notna(conf_val) else None,
        })

    result = {
        "filename": filename,
        "text_column": chosen_col,
        "available_columns": [str(c) for c in df.columns],
        "summary": summary,
        "rows": rows,
        "filter_applied": sentiment_filter,
        "truncated": truncated,
    }
    return result, work_df


def audit_sample_reviews(pipeline: Any, *, sentiment_filter: str = "all") -> Dict[str, Any]:
    df = pd.DataFrame({"review_text": SAMPLE_BATCH_REVIEWS})
    result, _ = _run_dataframe_audit(
        df,
        pipeline=pipeline,
        text_column="review_text",
        sentiment_filter=sentiment_filter,
        filename="sample_25_reviews.csv",
    )
    return result


def audit_json_reviews(
    reviews: List[str],
    pipeline: Any,
    *,
    sentiment_filter: str = "all",
    max_rows: int = 50000,
) -> Dict[str, Any]:
    df = pd.DataFrame({"review_text": reviews})
    result, _ = _run_dataframe_audit(
        df,
        pipeline=pipeline,
        text_column="review_text",
        sentiment_filter=sentiment_filter,
        max_rows=max_rows,
    )
    return result


def audit_uploaded_file(
    raw_bytes: bytes,
    filename: Optional[str],
    pipeline: Any,
    *,
    text_column: Optional[str] = None,
    sentiment_filter: str = "all",
    max_upload_mb: int = 10,
    max_rows: int = 50000,
) -> Dict[str, Any]:
    ext = validate_upload_metadata(filename, len(raw_bytes), max_upload_mb=max_upload_mb)
    buffer = io.BytesIO(raw_bytes)
    try:
        if ext == ".csv":
            df = pd.read_csv(buffer)
        elif ext == ".tsv":
            df = pd.read_csv(buffer, sep="\t")
        else:
            df = pd.read_excel(buffer)
    except Exception as exc:
        raise ValidationAppError(f"Could not parse uploaded file '{filename}': {exc}") from exc

    result, _ = _run_dataframe_audit(
        df,
        pipeline=pipeline,
        text_column=text_column,
        sentiment_filter=sentiment_filter,
        filename=filename,
        max_rows=max_rows,
    )
    return result


def export_reviews_csv(reviews: List[str], pipeline: Any, *, max_rows: int = 50000) -> str:
    """Runs batch inference and returns a formula-injection-safe CSV string."""
    df = pd.DataFrame({"review_text": reviews})
    _, audited_df = _run_dataframe_audit(
        df,
        pipeline=pipeline,
        text_column="review_text",
        sentiment_filter="all",
        max_rows=max_rows,
    )
    safe_df = audited_df.map(sanitize_csv_cell)
    buf = io.StringIO()
    safe_df.to_csv(buf, index=False)
    return buf.getvalue()
