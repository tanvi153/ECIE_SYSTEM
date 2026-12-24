"""
Smart Product Recommender Service.

Preserves exact parity with Streamlit's Smart Business Ranking formula:
    composite_score = 0.65 * sim_score + 0.25 * (avg_rating / 5.0)
                      + 0.10 * min(1.0, log1p(review_count) / log1p(100))
while exposing full 60,000-product catalog search with pagination.
"""

import math
from typing import Any, Dict, List, Optional

import pandas as pd

from app.schemas.common import PaginationMeta


def _row_to_catalog_item(row: pd.Series) -> Dict[str, Any]:
    return {
        "parent_asin": str(row["parent_asin"]),
        "product_title": str(row["product_title"]),
        "category": str(row.get("category", "")),
        "main_category": str(row.get("main_category", "")),
        "price": float(row["price"]) if pd.notnull(row.get("price")) else None,
        "avg_rating": float(row["avg_rating"]) if pd.notnull(row.get("avg_rating")) else None,
        "review_count": int(row["review_count"]) if pd.notnull(row.get("review_count")) else 0,
    }


def list_catalog(
    catalog_df: pd.DataFrame,
    *,
    search: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
) -> Dict[str, Any]:
    """Returns a paginated, searchable slice of the 60k-product catalog."""
    df = catalog_df
    if search and search.strip():
        needle = search.strip().lower()
        mask = (
            df["product_title"].astype(str).str.lower().str.contains(needle, regex=False)
            | df["parent_asin"].astype(str).str.lower().str.contains(needle, regex=False)
            | df["category"].astype(str).str.lower().str.contains(needle, regex=False)
        )
        df = df[mask]

    total = len(df)
    start = (page - 1) * page_size
    end = start + page_size
    page_df = df.iloc[start:end]

    return {
        "items": [_row_to_catalog_item(row) for _, row in page_df.iterrows()],
        "pagination": PaginationMeta.build(page=page, page_size=page_size, total_items=total).model_dump(),
    }


def query_recommendations(
    bundle: Dict[str, Any],
    catalog_df: pd.DataFrame,
    asin_to_idx: Dict[str, int],
    *,
    mode: str = "text",
    query: str,
    ranking: str = "smart",
    min_rating: float = 3.0,
    top_n: int = 5,
) -> Dict[str, Any]:
    """Returns top-N recommended products using cosine similarity + optional business re-ranking."""
    vectorizer = bundle["vectorizer"]
    nn_model = bundle["nn_model"]
    query_str = query.strip()
    upper_query = query_str.upper()

    target_product: Optional[Dict[str, Any]] = None
    raw_candidates: List[tuple[float, int]] = []
    message: Optional[str] = None

    if mode == "asin":
        if upper_query not in asin_to_idx:
            return {
                "query": query_str,
                "mode": mode,
                "ranking": ranking,
                "min_rating": min_rating,
                "target_product": None,
                "recommendations": [],
                "message": f"Product ASIN '{query_str}' was not found in the 60,000-product catalog.",
            }
        target_idx = asin_to_idx[upper_query]
        target_product = _row_to_catalog_item(catalog_df.iloc[target_idx])
        item_vec = nn_model._fit_X[target_idx]
        fetch_count = min(len(catalog_df), top_n * 6 + 1)
        distances, indices = nn_model.kneighbors(item_vec, n_neighbors=fetch_count)
        raw_candidates = [
            (float(dist), int(idx))
            for dist, idx in zip(distances[0], indices[0])
            if int(idx) != target_idx
        ]
    else:
        q_vec = vectorizer.transform([query_str])
        if q_vec.nnz == 0:
            return {
                "query": query_str,
                "mode": mode,
                "ranking": ranking,
                "min_rating": min_rating,
                "target_product": None,
                "recommendations": [],
                "message": (
                    f"No direct vocabulary match for '{query_str}'. "
                    "Try terms like 'Filter', 'Ice Maker', 'Subscription', or 'Headphones'."
                ),
            }
        fetch_count = min(len(catalog_df), top_n * 6)
        distances, indices = nn_model.kneighbors(q_vec, n_neighbors=fetch_count)
        raw_candidates = [
            (float(dist), int(idx))
            for dist, idx in zip(distances[0], indices[0])
        ]

    scored: List[Dict[str, Any]] = []
    for dist, idx in raw_candidates:
        row = catalog_df.iloc[idx]
        avg_r = float(row["avg_rating"]) if pd.notnull(row.get("avg_rating")) else 0.0
        r_count = int(row["review_count"]) if pd.notnull(row.get("review_count")) else 0
        if avg_r < min_rating:
            continue

        sim_score = max(0.0, min(1.0, 1.0 - dist))
        if ranking == "smart":
            quality_score = avg_r / 5.0
            pop_score = min(1.0, math.log1p(r_count) / math.log1p(100))
            composite_score = (0.65 * sim_score) + (0.25 * quality_score) + (0.10 * pop_score)
        else:
            composite_score = sim_score

        scored.append({
            "row": row,
            "sim_score": round(sim_score, 4),
            "composite_score": round(composite_score, 4),
            "is_top_rated": avg_r >= 4.5 and r_count >= 5,
        })

    scored.sort(key=lambda item: item["composite_score"], reverse=True)
    final_picks = scored[:top_n]

    recommendations = []
    for rank_i, item in enumerate(final_picks, start=1):
        base = _row_to_catalog_item(item["row"])
        recommendations.append({
            "rank": rank_i,
            **base,
            "similarity_score": item["sim_score"],
            "composite_score": item["composite_score"],
            "is_top_rated": item["is_top_rated"],
        })

    if not recommendations:
        message = f"No products found meeting the minimum rating threshold of {min_rating:.1f}★."

    return {
        "query": query_str,
        "mode": mode,
        "ranking": ranking,
        "min_rating": min_rating,
        "target_product": target_product,
        "recommendations": recommendations,
        "message": message,
    }
