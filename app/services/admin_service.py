"""
Platform Administrator Analytics Service.

Provides cross-brand marketplace intelligence, store deep-dives, side-by-side
brand comparison, and cross-brand catalog health — reusing `analytics_service`.
"""

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from app.core.exceptions import NotFoundError, ValidationAppError
from app.services import analytics_service


def _build_brand_rows(seller_df: pd.DataFrame) -> List[Dict[str, Any]]:
    if seller_df.empty:
        return []
    rows: List[Dict[str, Any]] = []
    for (store_id, store_name), grp in seller_df.groupby(["store_id", "store_name"]):
        total_rev = int(grp["total_reviews"].sum())
        pos = int(grp["positive_reviews"].sum())
        neg = int(grp["negative_reviews"].sum())
        avg_r = float((grp["avg_rating"] * grp["total_reviews"]).sum() / total_rev) if total_rev > 0 else 0.0
        nss = ((pos - neg) / max(total_rev, 1)) * 100.0
        pos_pct = (pos / max(total_rev, 1)) * 100.0
        rows.append({
            "store_id": int(store_id),
            "store_name": str(store_name),
            "total_products": int(len(grp)),
            "total_reviews": total_rev,
            "avg_rating": round(avg_r, 2),
            "positive_reviews": pos,
            "negative_reviews": neg,
            "net_sentiment_score": round(nss, 1),
            "positive_pct": round(pos_pct, 1),
        })
    rows.sort(key=lambda r: r["avg_rating"], reverse=True)
    return rows


def get_admin_dashboard(seller_df: pd.DataFrame, powerbi_df: pd.DataFrame) -> Dict[str, Any]:
    brands = _build_brand_rows(seller_df)
    total_stores = len(brands)
    total_products = int(len(seller_df)) if not seller_df.empty else 0
    total_rev_seller = int(seller_df["total_reviews"].sum()) if not seller_df.empty else 0

    overall_rating = (
        round(float((seller_df["avg_rating"] * seller_df["total_reviews"]).sum() / max(total_rev_seller, 1)), 2)
        if not seller_df.empty
        else 0.0
    )
    overall_nss = (
        round(
            float(
                (seller_df["positive_reviews"].sum() - seller_df["negative_reviews"].sum())
                / max(total_rev_seller, 1)
                * 100.0
            ),
            1,
        )
        if not seller_df.empty
        else 0.0
    )

    pbi_total = int(powerbi_df["review_count"].sum()) if not powerbi_df.empty else total_rev_seller
    verified_pct = (
        round(float(powerbi_df["verified_reviews"].sum() / max(pbi_total, 1) * 100.0), 1)
        if not powerbi_df.empty and "verified_reviews" in powerbi_df.columns
        else 0.0
    )

    trends = analytics_service.get_macro_trends(powerbi_df)

    category_ratings: List[Dict[str, Any]] = []
    if not powerbi_df.empty:
        w = powerbi_df.assign(wr=powerbi_df["avg_rating"] * powerbi_df["review_count"])
        cg = w.groupby("category", as_index=False).agg(wr_sum=("wr", "sum"), rev=("review_count", "sum"))
        cg["avg_rating"] = cg["wr_sum"] / cg["rev"].clip(lower=1)
        category_ratings = [
            {
                "category": str(r["category"]),
                "avg_rating": round(float(r["avg_rating"]), 2),
                "review_count": int(r["rev"]),
            }
            for _, r in cg.sort_values("avg_rating", ascending=False).iterrows()
        ]

    top_brands = brands[:5]
    underperforming = sorted(brands, key=lambda r: (r["avg_rating"], r["net_sentiment_score"]))[:5]

    return {
        "total_monitored_stores": total_stores,
        "total_reviews": pbi_total,
        "total_monitored_products": total_products,
        "overall_avg_rating": overall_rating,
        "overall_nss": overall_nss,
        "verified_purchase_pct": verified_pct,
        "brand_performance": brands,
        "top_brands": top_brands,
        "underperforming_brands": underperforming,
        "category_sentiment": trends["category_sentiment"],
        "category_ratings": category_ratings,
        "yearly_trends": trends["yearly_trends"],
        "data_source": "snapshot",
    }


def get_store_detail(
    seller_df: pd.DataFrame,
    powerbi_df: pd.DataFrame,
    *,
    store_id: int,
) -> Dict[str, Any]:
    kpis = analytics_service.get_dashboard_kpis(seller_df, powerbi_df, store_id=store_id)
    benchmarks = analytics_service.get_benchmarks(seller_df, store_id=store_id)
    matrix = analytics_service.get_products_matrix(seller_df, store_id=store_id, page=1, page_size=1)
    return {
        "kpis": kpis,
        "benchmarks": benchmarks,
        "hero_products": matrix["hero_products"],
        "at_risk_products": matrix["at_risk_products"],
        "total_products": matrix["pagination"]["total_items"],
    }


def compare_stores(seller_df: pd.DataFrame, *, store_ids: List[int]) -> Dict[str, Any]:
    unique_ids = list(dict.fromkeys(store_ids))
    if len(unique_ids) < 2 or len(unique_ids) > 5:
        raise ValidationAppError("Please provide between 2 and 5 distinct store IDs to compare.")

    all_brands = {row["store_id"]: row for row in _build_brand_rows(seller_df)}
    selected: List[Dict[str, Any]] = []
    tier_breakdown: Dict[str, List[Dict[str, Any]]] = {}

    for sid in unique_ids:
        if sid not in all_brands:
            raise NotFoundError(f"Storefront with store_id={sid} was not found.")
        row = all_brands[sid]
        selected.append(row)
        bench = analytics_service.get_benchmarks(seller_df, store_id=sid)
        tier_breakdown[row["store_name"]] = bench["price_tiers"]

    return {
        "stores": selected,
        "price_tier_breakdown": tier_breakdown,
    }


def get_catalog_intelligence(seller_df: pd.DataFrame) -> Dict[str, Any]:
    if seller_df.empty:
        return {
            "total_products": 0,
            "hero_count": 0,
            "standard_count": 0,
            "at_risk_count": 0,
            "categories": [],
            "price_tiers": [],
            "top_hero_products": [],
            "top_at_risk_products": [],
        }

    hero_mask = seller_df["avg_rating"] >= 3.8
    risk_mask = seller_df["avg_rating"] <= 3.0
    std_mask = (~hero_mask) & (~risk_mask)

    cat_rows: List[Dict[str, Any]] = []
    for cat, grp in seller_df.groupby("category"):
        rev = int(grp["total_reviews"].sum())
        avg_r = float((grp["avg_rating"] * grp["total_reviews"]).sum() / max(rev, 1))
        h = int((grp["avg_rating"] >= 3.8).sum())
        rk = int((grp["avg_rating"] <= 3.0).sum())
        cat_rows.append({
            "category": str(cat),
            "total_products": int(len(grp)),
            "total_reviews": rev,
            "avg_rating": round(avg_r, 2),
            "hero_count": h,
            "standard_count": int(len(grp) - h - rk),
            "at_risk_count": rk,
        })
    cat_rows.sort(key=lambda c: c["total_reviews"], reverse=True)

    bench = analytics_service.get_benchmarks(seller_df, store_id=None)
    top_hero_df = seller_df[hero_mask].sort_values(by=["total_reviews", "avg_rating"], ascending=[False, False]).head(10)
    top_risk_df = seller_df[risk_mask].sort_values(by=["total_reviews", "avg_rating"], ascending=[False, True]).head(10)

    def _convert(row: pd.Series) -> Dict[str, Any]:
        rating = float(row["avg_rating"])
        tier = "hero" if rating >= 3.8 else ("at_risk" if rating <= 3.0 else "standard")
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

    return {
        "total_products": int(len(seller_df)),
        "hero_count": int(hero_mask.sum()),
        "standard_count": int(std_mask.sum()),
        "at_risk_count": int(risk_mask.sum()),
        "categories": cat_rows,
        "price_tiers": bench["price_tiers"],
        "top_hero_products": [_convert(r) for _, r in top_hero_df.iterrows()],
        "top_at_risk_products": [_convert(r) for _, r in top_risk_df.iterrows()],
    }
