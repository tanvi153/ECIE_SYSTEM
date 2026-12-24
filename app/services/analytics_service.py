"""
Merchant Analytics, Voice of Customer, Benchmarks, Trends & Admin Overview Service.

Maintains feature parity with View 1 of `app/streamlit_app.py` using the
pre-aggregated snapshots for low-latency analytics and optional PostgreSQL
store resolution. Clearly flags illustrative VoC advisory templates.
"""

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.db.models import Store
from app.schemas.common import PaginationMeta

ILLUSTRATIVE_PAIN_POINTS = [
    {"phrase": "waste of money", "weight": -1.18, "polarity": "negative"},
    {"phrase": "stopped working", "weight": -0.95, "polarity": "negative"},
    {"phrase": "defective", "weight": -0.91, "polarity": "negative"},
    {"phrase": "peeled off", "weight": -0.86, "polarity": "negative"},
    {"phrase": "overheating", "weight": -0.82, "polarity": "negative"},
    {"phrase": "broke after", "weight": -0.79, "polarity": "negative"},
    {"phrase": "poor quality", "weight": -0.74, "polarity": "negative"},
]

ILLUSTRATIVE_STRENGTHS = [
    {"phrase": "durable", "weight": 0.88, "polarity": "positive"},
    {"phrase": "crystal clear", "weight": 0.81, "polarity": "positive"},
    {"phrase": "fast charging", "weight": 0.76, "polarity": "positive"},
    {"phrase": "great sound", "weight": 0.73, "polarity": "positive"},
    {"phrase": "comfortable", "weight": 0.69, "polarity": "positive"},
    {"phrase": "easy setup", "weight": 0.65, "polarity": "positive"},
    {"phrase": "high quality", "weight": 0.62, "polarity": "positive"},
]

ILLUSTRATIVE_ADVISORIES = [
    {
        "category": "quality",
        "title": "Quality Control Advisory",
        "summary": "Durability and sudden component failure are frequent triggers in 1-star reviews.",
        "action": "Request supplier audit for solder-joint flex fatigue and adhesive thickness.",
        "severity": "info",
        "is_illustrative": True,
    },
    {
        "category": "packaging",
        "title": "Packaging & Fulfillment",
        "summary": "Cosmetic transit scuffs drive avoidable negative reviews and return friction.",
        "action": "Upgrade fulfillment packaging tier to bubble-cushioning for fragile listings.",
        "severity": "warning",
        "is_illustrative": True,
    },
    {
        "category": "listing",
        "title": "Listing Accuracy Optimization",
        "summary": "Sizing and compatibility confusion contribute to avoidable dissatisfaction.",
        "action": "Add an explicit compatibility matrix in listing image slot #3.",
        "severity": "success",
        "is_illustrative": True,
    },
]


def _resolve_store_name(
    seller_df: pd.DataFrame,
    store_id: Optional[int],
    db: Optional[Session] = None,
) -> Optional[str]:
    if store_id is None:
        return None
    if not seller_df.empty and "store_id" in seller_df.columns:
        matched = seller_df[seller_df["store_id"] == store_id]
        if not matched.empty:
            return str(matched["store_name"].iloc[0])
    if db is not None:
        store = db.query(Store).filter(Store.store_id == store_id).first()
        if store is not None and store.store_name:
            return str(store.store_name)
    raise NotFoundError(f"Storefront with store_id={store_id} was not found.")


def _compute_store_slice(
    seller_df: pd.DataFrame,
    store_id: Optional[int],
    store_name: Optional[str],
) -> pd.DataFrame:
    if seller_df.empty:
        return seller_df
    if store_id is not None and "store_id" in seller_df.columns:
        return seller_df[seller_df["store_id"] == store_id].copy()
    if store_name is not None:
        return seller_df[seller_df["store_name"] == store_name].copy()
    return seller_df.copy()


def get_dashboard_kpis(
    seller_df: pd.DataFrame,
    powerbi_df: pd.DataFrame,
    *,
    store_id: Optional[int],
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    store_name = _resolve_store_name(seller_df, store_id, db) if store_id is not None else "All Marketplace"
    dff = _compute_store_slice(seller_df, store_id, store_name if store_id is not None else None)

    total_reviews = int(dff["total_reviews"].sum()) if not dff.empty else 0
    avg_rating = (
        float((dff["avg_rating"] * dff["total_reviews"]).sum() / total_reviews)
        if total_reviews > 0
        else 0.0
    )
    pos_reviews = int(dff["positive_reviews"].sum()) if not dff.empty else 0
    neg_reviews = int(dff["negative_reviews"].sum()) if not dff.empty else 0
    neutral_reviews = max(0, total_reviews - pos_reviews - neg_reviews)
    dissatisfaction_rate = (neg_reviews / max(total_reviews, 1)) * 100.0
    net_sentiment_score = ((pos_reviews - neg_reviews) / max(total_reviews, 1)) * 100.0

    verified_pct: Optional[float] = None
    if not powerbi_df.empty and "verified_reviews" in powerbi_df.columns:
        pbi_slice = powerbi_df if store_id is None else powerbi_df[powerbi_df["store_name"] == store_name]
        pbi_total = int(pbi_slice["review_count"].sum()) if not pbi_slice.empty else 0
        if pbi_total > 0:
            verified_pct = round(float(pbi_slice["verified_reviews"].sum() / pbi_total * 100.0), 1)

    return {
        "store_id": store_id,
        "store_name": store_name,
        "total_reviews": total_reviews,
        "avg_rating": round(avg_rating, 2),
        "positive_reviews": pos_reviews,
        "negative_reviews": neg_reviews,
        "neutral_reviews": neutral_reviews,
        "net_sentiment_score": round(net_sentiment_score, 1),
        "dissatisfaction_rate": round(dissatisfaction_rate, 1),
        "verified_purchase_pct": verified_pct,
        "data_source": "snapshot",
    }


def get_voice_of_customer(
    seller_df: pd.DataFrame,
    feedback_map: Dict[str, Dict[str, List[Dict[str, Any]]]],
    *,
    store_id: Optional[int],
    limit: int = 10,
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    store_name = _resolve_store_name(seller_df, store_id, db) if store_id is not None else "All Marketplace"
    if store_id is not None:
        raw_samples = feedback_map.get(store_name, {}).get("negative", [])[:limit]
    else:
        raw_samples = []
        for s_name in sorted(feedback_map.keys()):
            raw_samples.extend(feedback_map[s_name].get("negative", [])[:2])
            if len(raw_samples) >= limit:
                break
        raw_samples = raw_samples[:limit]

    recent_feedback = [
        {
            "product": str(item.get("product", "Product")),
            "rating": float(item.get("rating", 1.0)),
            "title": str(item.get("title", "Review")),
            "text": str(item.get("text", "")),
            "sentiment": "negative",
        }
        for item in raw_samples
    ]

    return {
        "store_name": store_name,
        "pain_points": list(ILLUSTRATIVE_PAIN_POINTS),
        "strengths": list(ILLUSTRATIVE_STRENGTHS),
        "advisories": list(ILLUSTRATIVE_ADVISORIES),
        "recent_negative_feedback": recent_feedback,
    }


def _row_to_product_metric(row: pd.Series) -> Dict[str, Any]:
    rating = float(row["avg_rating"])
    if rating >= 3.8:
        tier = "hero"
    elif rating <= 3.0:
        tier = "at_risk"
    else:
        tier = "standard"
    return {
        "parent_asin": str(row["parent_asin"]),
        "product_title": str(row["product_title"]),
        "category": str(row["category"]),
        "price": round(float(row["price"]), 2),
        "avg_rating": round(rating, 2),
        "total_reviews": int(row["total_reviews"]),
        "positive_reviews": int(row["positive_reviews"]),
        "negative_reviews": int(row["negative_reviews"]),
        "positive_pct": round(float(row["positive_pct"]), 1),
        "tier": tier,
    }


def get_products_matrix(
    seller_df: pd.DataFrame,
    *,
    store_id: Optional[int],
    category: Optional[str] = None,
    tier: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    store_name = _resolve_store_name(seller_df, store_id, db) if store_id is not None else "All Marketplace"
    dff = _compute_store_slice(seller_df, store_id, store_name if store_id is not None else None)

    if dff.empty:
        return {
            "store_name": store_name,
            "hero_products": [],
            "at_risk_products": [],
            "products": [],
            "pagination": PaginationMeta.build(page=page, page_size=page_size, total_items=0).model_dump(),
        }

    hero_df = dff[dff["avg_rating"] >= 3.8].sort_values(by="total_reviews", ascending=False).head(5)
    at_risk_df = dff[dff["avg_rating"] <= 3.0].sort_values(by="total_reviews", ascending=False).head(5)

    filtered = dff
    if category and category.strip():
        filtered = filtered[filtered["category"] == category.strip()]
    if tier == "hero":
        filtered = filtered[filtered["avg_rating"] >= 3.8]
    elif tier == "at_risk":
        filtered = filtered[filtered["avg_rating"] <= 3.0]
    elif tier == "standard":
        filtered = filtered[(filtered["avg_rating"] > 3.0) & (filtered["avg_rating"] < 3.8)]

    filtered = filtered.sort_values(by="total_reviews", ascending=False)
    total = len(filtered)
    start = (page - 1) * page_size
    page_df = filtered.iloc[start:start + page_size]

    return {
        "store_name": store_name,
        "hero_products": [_row_to_product_metric(r) for _, r in hero_df.iterrows()],
        "at_risk_products": [_row_to_product_metric(r) for _, r in at_risk_df.iterrows()],
        "products": [_row_to_product_metric(r) for _, r in page_df.iterrows()],
        "pagination": PaginationMeta.build(page=page, page_size=page_size, total_items=total).model_dump(),
    }


def get_benchmarks(
    seller_df: pd.DataFrame,
    *,
    store_id: Optional[int],
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    store_name = _resolve_store_name(seller_df, store_id, db) if store_id is not None else "All Marketplace"
    dff = _compute_store_slice(seller_df, store_id, store_name if store_id is not None else None)

    all_rev = int(seller_df["total_reviews"].sum()) if not seller_df.empty else 0
    all_avg_rating = (
        float((seller_df["avg_rating"] * seller_df["total_reviews"]).sum() / all_rev)
        if all_rev > 0
        else 0.0
    )
    all_nss = (
        float((seller_df["positive_reviews"].sum() - seller_df["negative_reviews"].sum()) / all_rev * 100.0)
        if all_rev > 0
        else 0.0
    )

    store_rev = int(dff["total_reviews"].sum()) if not dff.empty else 0
    store_avg_rating = (
        float((dff["avg_rating"] * dff["total_reviews"]).sum() / store_rev)
        if store_rev > 0
        else 0.0
    )
    store_nss = (
        float((dff["positive_reviews"].sum() - dff["negative_reviews"].sum()) / store_rev * 100.0)
        if store_rev > 0
        else 0.0
    )

    price_tiers: List[Dict[str, Any]] = []
    if not dff.empty:
        tier_df = dff.copy()
        tier_df["tier"] = pd.cut(
            tier_df["price"],
            bins=[0, 25, 75, 150, float("inf")],
            labels=["Budget (<$25)", "Mid-Range ($25-$75)", "Upper Mid ($75-$150)", "Premium ($150+)"],
        )
        tier_df["weighted_rating"] = tier_df["avg_rating"] * tier_df["total_reviews"]
        grouped = (
            tier_df.groupby("tier", observed=False)
            .agg(
                products=("parent_asin", "count"),
                weighted_rating_sum=("weighted_rating", "sum"),
                total_reviews=("total_reviews", "sum"),
            )
            .reset_index()
        )
        grouped["avg_rating"] = np.where(
            grouped["total_reviews"] > 0,
            grouped["weighted_rating_sum"] / grouped["total_reviews"],
            0.0,
        )
        for _, row in grouped.iterrows():
            price_tiers.append({
                "tier": str(row["tier"]),
                "products": int(row["products"]),
                "total_reviews": int(row["total_reviews"]),
                "avg_rating": round(float(row["avg_rating"]), 2),
            })

    return {
        "store_name": store_name,
        "comparison": [
            {
                "metric": "Average Rating (★)",
                "store_value": round(store_avg_rating, 2),
                "platform_avg": round(all_avg_rating, 2),
            },
            {
                "metric": "Net Sentiment Score (%)",
                "store_value": round(store_nss, 1),
                "platform_avg": round(all_nss, 1),
            },
        ],
        "price_tiers": price_tiers,
    }


def get_macro_trends(
    powerbi_df: pd.DataFrame,
    *,
    category: Optional[str] = None,
    year_from: Optional[int] = None,
    year_to: Optional[int] = None,
) -> Dict[str, Any]:
    if powerbi_df.empty:
        return {"category_sentiment": [], "yearly_trends": [], "data_source": "snapshot"}

    dff = powerbi_df.copy()
    if category and category.strip():
        dff = dff[dff["category"] == category.strip()]
    if year_from is not None:
        dff = dff[dff["review_year"] >= year_from]
    if year_to is not None:
        dff = dff[dff["review_year"] <= year_to]

    if dff.empty:
        return {"category_sentiment": [], "yearly_trends": [], "data_source": "snapshot"}

    cat_summary = dff.groupby(["category", "sentiment"], as_index=False)["review_count"].sum()
    cat_totals = cat_summary.groupby("category")["review_count"].transform("sum").clip(lower=1)
    cat_summary["pct"] = (cat_summary["review_count"] / cat_totals) * 100.0

    category_sentiment = [
        {
            "category": str(r["category"]),
            "sentiment": str(r["sentiment"]),
            "review_count": int(r["review_count"]),
            "percentage": round(float(r["pct"]), 1),
        }
        for _, r in cat_summary.iterrows()
    ]

    weighted = dff.assign(weighted_rating=dff["avg_rating"] * dff["review_count"])
    yearly = weighted.groupby(["review_year", "category"], as_index=False).agg(
        weighted_rating_sum=("weighted_rating", "sum"),
        review_count=("review_count", "sum"),
    )
    yearly["avg_rating"] = yearly["weighted_rating_sum"] / yearly["review_count"].clip(lower=1)
    yearly = yearly.sort_values(by=["review_year", "category"])

    yearly_trends = [
        {
            "review_year": int(r["review_year"]),
            "category": str(r["category"]),
            "avg_rating": round(float(r["avg_rating"]), 2),
            "review_count": int(r["review_count"]),
        }
        for _, r in yearly.iterrows()
    ]

    return {
        "category_sentiment": category_sentiment,
        "yearly_trends": yearly_trends,
        "data_source": "snapshot",
    }


def get_admin_overview(
    seller_df: pd.DataFrame,
    powerbi_df: pd.DataFrame,
    *,
    sentiment_classes: List[str],
) -> Dict[str, Any]:
    total_reviews = int(powerbi_df["review_count"].sum()) if not powerbi_df.empty else 0
    monitored_stores = int(seller_df["store_name"].nunique()) if not seller_df.empty else 0
    verified_pct = (
        round(float(powerbi_df["verified_reviews"].sum() / max(total_reviews, 1) * 100.0), 1)
        if not powerbi_df.empty and "verified_reviews" in powerbi_df.columns
        else 0.0
    )

    category_sentiment: List[Dict[str, Any]] = []
    top_stores: List[Dict[str, Any]] = []

    if not powerbi_df.empty:
        cat_summary = powerbi_df.groupby(["category", "sentiment"], as_index=False)["review_count"].sum()
        cat_totals = cat_summary.groupby("category")["review_count"].transform("sum").clip(lower=1)
        cat_summary["pct"] = (cat_summary["review_count"] / cat_totals) * 100.0
        category_sentiment = [
            {
                "category": str(r["category"]),
                "sentiment": str(r["sentiment"]),
                "review_count": int(r["review_count"]),
                "percentage": round(float(r["pct"]), 1),
            }
            for _, r in cat_summary.iterrows()
        ]

        named = powerbi_df[powerbi_df["store_name"] != "Other Verified Stores"]
        store_summary = named.groupby(["store_name", "sentiment"], as_index=False)["review_count"].sum()
        top_names = store_summary.groupby("store_name")["review_count"].sum().nlargest(8).index
        store_summary = store_summary[store_summary["store_name"].isin(top_names)]
        top_stores = [
            {
                "store_name": str(r["store_name"]),
                "sentiment": str(r["sentiment"]),
                "review_count": int(r["review_count"]),
            }
            for _, r in store_summary.iterrows()
        ]

    return {
        "total_reviews": total_reviews,
        "monitored_stores": monitored_stores,
        "verified_purchase_pct": verified_pct,
        "sentiment_model_classes": sentiment_classes,
        "category_sentiment": category_sentiment,
        "top_stores": top_stores,
        "data_source": "snapshot",
    }


def list_monitored_stores(
    seller_df: pd.DataFrame,
    *,
    search: Optional[str] = None,
) -> List[Dict[str, Any]]:
    if seller_df.empty:
        return []
    grouped = (
        seller_df.groupby(["store_id", "store_name"], as_index=False)
        .agg(
            total_products=("parent_asin", "count"),
            total_reviews=("total_reviews", "sum"),
        )
        .sort_values(by="store_id")
    )
    if search and search.strip():
        needle = search.strip().lower()
        grouped = grouped[grouped["store_name"].astype(str).str.lower().str.contains(needle, regex=False)]
    return [
        {
            "store_id": int(r["store_id"]),
            "store_name": str(r["store_name"]),
            "total_products": int(r["total_products"]),
            "total_reviews": int(r["total_reviews"]),
        }
        for _, r in grouped.iterrows()
    ]
