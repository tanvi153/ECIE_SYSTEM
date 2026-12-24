"""
Individual Customer Product Discovery, Real Review Analysis & Hero Recommendations Service.

Reuses the 25,000 reviewed warehouse catalog snapshot (`price_vs_rating_catalog.csv`)
for fast browsing/filtering AND queries live `ecie_fastapi_db` (`reviews` + `review_text`)
on indexed `parent_asin` for authentic single-product review excerpts and real
positive/negative keyword themes. Never exposes merchant store analytics or admin data.
"""

from collections import Counter
import math
import re
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.schemas.common import PaginationMeta
from app.utils.text_preprocessing import clean_text_for_inference

_WORD_RE = re.compile(r"\b[a-z]{3,}\b")
_PLACEHOLDER_TITLE_RE = re.compile(r"\bItem\s+[A-Z0-9]{5,}\b")
_TOPIC_STOP_EXTRA = frozenset({
    "great", "good", "best", "love", "loved", "nice", "awesome", "perfect", "excellent",
    "amazing", "works", "work", "working", "worked", "bad", "poor", "worst", "terrible",
    "broken", "broke", "cheap", "money", "worth", "price", "stars", "star", "recommend",
    "disappointed", "waste", "returned", "return", "refund", "months", "month", "years",
    "year", "days", "day", "weeks", "week", "first", "little", "pretty", "fine", "happy",
    "better", "think", "thought", "quality", "looks", "look", "feel", "feels", "super",
    "these", "those", "over", "under", "pair", "while", "since", "through", "thing",
    "things", "never", "always", "every", "same", "does", "done", "again", "back",
})
_STOPWORDS = frozenset({
    "the", "and", "for", "that", "this", "with", "have", "has", "had", "was", "were",
    "are", "but", "not", "you", "your", "they", "them", "their", "from", "will", "would",
    "could", "should", "can", "cant", "just", "very", "really", "get", "got", "one", "two",
    "all", "out", "about", "when", "what", "which", "there", "been", "more", "than", "also",
    "into", "some", "only", "other", "after", "before", "because", "even", "much", "too",
    "use", "used", "using", "item", "product", "amazon", "buy", "bought", "ordered", "purchase",
    "time", "like", "make", "made", "still", "back", "now", "well", "does", "did", "dont",
    "its", "it", "my", "our", "his", "her", "she", "him", "who", "how", "why", "then",
})


def _quality_label(avg_rating: float, positive_pct: float) -> str:
    if avg_rating >= 4.0 and positive_pct >= 75.0:
        return "Strongly Rated"
    if avg_rating >= 3.5:
        return "Generally Positive"
    if avg_rating >= 2.8:
        return "Mixed Feedback"
    return "Caution — Low Rated"


def _is_placeholder_title(title: str) -> bool:
    return bool(_PLACEHOLDER_TITLE_RE.search(str(title or "")))


def _row_to_card(row: pd.Series) -> Dict[str, Any]:
    avg_r = round(float(row["avg_rating"]), 2)
    pos_pct = round(float(row["positive_pct"]), 1)
    title = str(row["product_title"])
    return {
        "parent_asin": str(row["parent_asin"]),
        "product_title": title,
        "category": str(row["category"]),
        "price": round(float(row["price"]), 2),
        "price_tier": str(row.get("price_tier", "")),
        "total_reviews": int(row["total_reviews"]),
        "avg_rating": avg_r,
        "positive_pct": pos_pct,
        "quality_label": _quality_label(avg_r, pos_pct),
        "title_is_placeholder": _is_placeholder_title(title),
    }


def _extract_inferred_topics(texts: List[str], *, limit: int = 6) -> List[str]:
    counter: Counter[str] = Counter()
    for raw in texts:
        cleaned = clean_text_for_inference(raw)
        tokens = {
            tok for tok in _WORD_RE.findall(cleaned)
            if tok not in _STOPWORDS and tok not in _TOPIC_STOP_EXTRA and len(tok) >= 4
        }
        counter.update(tokens)
    return [word for word, count in counter.most_common(limit) if count >= 3]


def _extract_themes(texts: List[str], *, limit: int = 8) -> List[Dict[str, Any]]:
    counter: Counter[str] = Counter()
    for raw in texts:
        cleaned = clean_text_for_inference(raw)
        tokens = {tok for tok in _WORD_RE.findall(cleaned) if tok not in _STOPWORDS}
        counter.update(tokens)
    return [
        {"term": word, "mentions": int(count)}
        for word, count in counter.most_common(limit)
        if count >= 2
    ]


def get_categories(catalog_df: pd.DataFrame) -> List[Dict[str, Any]]:
    if catalog_df.empty:
        return []
    out: List[Dict[str, Any]] = []
    for cat, grp in catalog_df.groupby("category"):
        rev = int(grp["total_reviews"].sum())
        avg_r = float((grp["avg_rating"] * grp["total_reviews"]).sum() / max(rev, 1))
        out.append({
            "category": str(cat),
            "product_count": int(len(grp)),
            "total_reviews": rev,
            "avg_rating": round(avg_r, 2),
        })
    out.sort(key=lambda c: c["total_reviews"], reverse=True)
    return out


def get_customer_home(catalog_df: pd.DataFrame) -> Dict[str, Any]:
    if catalog_df.empty:
        return {
            "categories": [],
            "top_rated_products": [],
            "hero_products": [],
            "catalog_size": 0,
        }
    categories = get_categories(catalog_df)[:8]
    reliable = catalog_df[catalog_df["total_reviews"] >= 25]
    if reliable.empty:
        reliable = catalog_df

    top_rated_df = reliable.sort_values(
        by=["avg_rating", "total_reviews"], ascending=[False, False]
    ).head(8)

    hero_df = reliable[
        (reliable["avg_rating"] >= 4.0) & (reliable["positive_pct"] >= 75.0)
    ].sort_values(by="total_reviews", ascending=False).head(8)

    return {
        "categories": categories,
        "top_rated_products": [_row_to_card(r) for _, r in top_rated_df.iterrows()],
        "hero_products": [_row_to_card(r) for _, r in hero_df.iterrows()],
        "catalog_size": int(len(catalog_df)),
    }


def explore_products(
    catalog_df: pd.DataFrame,
    *,
    search: Optional[str] = None,
    category: Optional[str] = None,
    min_rating: Optional[float] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    sort: str = "most_reviewed",
    page: int = 1,
    page_size: int = 18,
) -> Dict[str, Any]:
    if catalog_df.empty:
        return {
            "items": [],
            "pagination": PaginationMeta.build(page=page, page_size=page_size, total_items=0).model_dump(),
        }

    dff = catalog_df
    if search and search.strip():
        needle = search.strip().lower()
        mask = (
            dff["product_title"].astype(str).str.lower().str.contains(needle, regex=False)
            | dff["parent_asin"].astype(str).str.lower().str.contains(needle, regex=False)
            | dff["category"].astype(str).str.lower().str.contains(needle, regex=False)
        )
        dff = dff[mask]
    if category and category.strip():
        dff = dff[dff["category"] == category.strip()]
    if min_rating is not None:
        dff = dff[dff["avg_rating"] >= min_rating]
    if min_price is not None:
        dff = dff[dff["price"] >= min_price]
    if max_price is not None:
        dff = dff[dff["price"] <= max_price]

    sort_map = {
        "most_reviewed": (["total_reviews", "avg_rating"], [False, False]),
        "top_rated": (["avg_rating", "total_reviews"], [False, False]),
        "highest_sentiment": (["positive_pct", "total_reviews"], [False, False]),
        "price_asc": (["price", "avg_rating"], [True, False]),
        "price_desc": (["price", "avg_rating"], [False, False]),
    }
    cols, asc = sort_map.get(sort, sort_map["most_reviewed"])
    dff = dff.sort_values(by=cols, ascending=asc)

    total = len(dff)
    start = (page - 1) * page_size
    page_df = dff.iloc[start:start + page_size]

    return {
        "items": [_row_to_card(r) for _, r in page_df.iterrows()],
        "pagination": PaginationMeta.build(page=page, page_size=page_size, total_items=total).model_dump(),
    }


def _lookup_catalog_row(catalog_df: pd.DataFrame, parent_asin: str) -> Optional[pd.Series]:
    if catalog_df.empty:
        return None
    target = parent_asin.strip().upper()
    matched = catalog_df[catalog_df["parent_asin"].astype(str).str.upper() == target]
    return matched.iloc[0] if not matched.empty else None


def analyze_product(
    catalog_df: pd.DataFrame,
    *,
    parent_asin: str,
    db: Optional[Session] = None,
    sample_limit: int = 5,
) -> Dict[str, Any]:
    asin = parent_asin.strip().upper()
    cat_row = _lookup_catalog_row(catalog_df, asin)

    reviews_source = "snapshot"
    pos_count = neg_count = neu_count = 0
    verified_pct: Optional[float] = None
    pos_samples: List[Dict[str, Any]] = []
    neg_samples: List[Dict[str, Any]] = []
    pos_texts: List[str] = []
    neg_texts: List[str] = []
    product_card: Optional[Dict[str, Any]] = _row_to_card(cat_row) if cat_row is not None else None

    if db is not None:
        try:
            agg = db.execute(
                text("""
                    SELECT
                        p.parent_asin,
                        p.product_title,
                        p.category,
                        COALESCE(p.price, 0) AS price,
                        COUNT(r.review_id) AS total_reviews,
                        ROUND(AVG(r.rating), 2) AS avg_rating,
                        COUNT(*) FILTER (WHERE r.sentiment = 'positive') AS pos_reviews,
                        COUNT(*) FILTER (WHERE r.sentiment = 'negative') AS neg_reviews,
                        COUNT(*) FILTER (WHERE r.sentiment = 'neutral') AS neu_reviews,
                        COUNT(*) FILTER (WHERE r.verified_purchase = true) AS verified_reviews
                    FROM products p
                    JOIN reviews r ON p.parent_asin = r.parent_asin
                    WHERE p.parent_asin = :asin
                    GROUP BY p.parent_asin, p.product_title, p.category, p.price;
                """),
                {"asin": asin},
            ).mappings().first()

            if agg is not None and int(agg["total_reviews"]) > 0:
                reviews_source = "database"
                total = int(agg["total_reviews"])
                pos_count = int(agg["pos_reviews"] or 0)
                neg_count = int(agg["neg_reviews"] or 0)
                neu_count = int(agg["neu_reviews"] or 0)
                pos_pct = round(pos_count / total * 100.0, 1)
                avg_r = round(float(agg["avg_rating"] or 0.0), 2)
                verified_pct = round(int(agg["verified_reviews"] or 0) / total * 100.0, 1)
                price = round(float(agg["price"] or 0.0), 2)
                tier = (
                    "1. Budget (under $25)" if price < 25
                    else "2. Mid-Range ($25-$75)" if price < 75
                    else "3. Upper Mid ($75-$150)" if price < 150
                    else "4. Premium ($150+)"
                )
                title_val = str(agg["product_title"] or agg["parent_asin"])
                product_card = {
                    "parent_asin": str(agg["parent_asin"]),
                    "product_title": title_val,
                    "category": str(agg["category"] or "General"),
                    "price": price,
                    "price_tier": tier,
                    "total_reviews": total,
                    "avg_rating": avg_r,
                    "positive_pct": pos_pct,
                    "quality_label": _quality_label(avg_r, pos_pct),
                    "title_is_placeholder": _is_placeholder_title(title_val),
                }

                # Fetch up to 80 recent/helpful reviews per polarity for theme mining & display
                for sentiment_label, sample_dest, text_dest in (
                    ("positive", pos_samples, pos_texts),
                    ("negative", neg_samples, neg_texts),
                ):
                    rev_rows = db.execute(
                        text("""
                            SELECT
                                r.rating,
                                r.sentiment,
                                COALESCE(r.verified_purchase, false) AS verified_purchase,
                                COALESCE(r.helpful_vote, 0) AS helpful_vote,
                                COALESCE(rt.review_title, '') AS review_title,
                                COALESCE(rt.review_text, '') AS review_text
                            FROM reviews r
                            JOIN review_text rt ON r.review_id = rt.review_id
                            WHERE r.parent_asin = :asin AND r.sentiment = :sent
                            ORDER BY r.helpful_vote DESC NULLS LAST, r.timestamp DESC NULLS LAST
                            LIMIT 60;
                        """),
                        {"asin": asin, "sent": sentiment_label},
                    ).mappings().all()
                    for idx, rv in enumerate(rev_rows):
                        body = str(rv["review_text"])
                        title = str(rv["review_title"])
                        text_dest.append(f"{title} {body}")
                        if idx < sample_limit:
                            sample_dest.append({
                                "rating": float(rv["rating"]),
                                "sentiment": str(rv["sentiment"]),
                                "verified_purchase": bool(rv["verified_purchase"]),
                                "helpful_vote": int(rv["helpful_vote"]),
                                "review_title": title or "Customer Review",
                                "review_text": body[:600],
                            })
        except Exception:
            # Graceful fallback to snapshot when live DB is unavailable (e.g., offline unit tests)
            try:
                db.rollback()
            except Exception:
                pass
            reviews_source = "snapshot"

    if product_card is None:
        raise NotFoundError(f"Reviewed product '{asin}' was not found.")

    if reviews_source == "snapshot" and cat_row is not None:
        total = int(cat_row["total_reviews"])
        pos_count = int(cat_row["positive_reviews"])
        neg_count = int(cat_row["negative_reviews"])
        neu_count = max(0, total - pos_count - neg_count)

    total_rev = max(product_card["total_reviews"], 1)
    pos_pct = round(pos_count / total_rev * 100.0, 1)
    neg_pct = round(neg_count / total_rev * 100.0, 1)
    neu_pct = round(neu_count / total_rev * 100.0, 1)

    return {
        "product": product_card,
        "positive_reviews": pos_count,
        "negative_reviews": neg_count,
        "neutral_reviews": neu_count,
        "positive_pct": pos_pct,
        "negative_pct": neg_pct,
        "neutral_pct": neu_pct,
        "verified_purchase_pct": verified_pct,
        "quality_summary": product_card["quality_label"],
        "appreciated_themes": _extract_themes(pos_texts, limit=8),
        "complaint_themes": _extract_themes(neg_texts, limit=8),
        "inferred_topics": _extract_inferred_topics(pos_texts + neg_texts, limit=6),
        "positive_reviews_sample": pos_samples,
        "negative_reviews_sample": neg_samples,
        "reviews_source": reviews_source,
    }


def get_hero_alternatives(
    catalog_df: pd.DataFrame,
    *,
    parent_asin: str,
    top_n: int = 5,
) -> Dict[str, Any]:
    target_row = _lookup_catalog_row(catalog_df, parent_asin)
    if target_row is None:
        raise NotFoundError(f"Product '{parent_asin}' was not found in the reviewed catalog.")

    target_card = _row_to_card(target_row)
    target_cat = str(target_row["category"])
    target_price = float(target_row["price"])
    target_rating = float(target_row["avg_rating"])
    target_pos_pct = float(target_row["positive_pct"])
    target_rev_count = int(target_row["total_reviews"])

    candidates = catalog_df[
        (catalog_df["category"] == target_cat)
        & (catalog_df["parent_asin"].astype(str).str.upper() != target_card["parent_asin"].upper())
        & (catalog_df["total_reviews"] >= 10)
    ].copy()

    if candidates.empty:
        return {
            "target_product": target_card,
            "alternatives": [],
        }

    # Price proximity similarity (1.0 when identical price, smoothly decaying)
    price_diff = (candidates["price"] - target_price).abs() / max(target_price, 1.0)
    sim_scores = (1.0 / (1.0 + price_diff)).clip(0.0, 1.0)
    rating_norm = (candidates["avg_rating"] / 5.0).clip(0.0, 1.0)
    sentiment_norm = (candidates["positive_pct"] / 100.0).clip(0.0, 1.0)
    pop_norm = (candidates["total_reviews"].apply(math.log1p) / math.log1p(500)).clip(0.0, 1.0)

    candidates = candidates.assign(
        _sim=sim_scores,
        _hero_score=(0.30 * sim_scores) + (0.30 * rating_norm) + (0.25 * sentiment_norm) + (0.15 * pop_norm),
    )

    # Prefer candidates with stronger or comparable customer satisfaction
    ranked = candidates.sort_values(
        by=["_hero_score", "avg_rating", "total_reviews"],
        ascending=[False, False, False],
    ).head(top_n)

    alternatives: List[Dict[str, Any]] = []
    for rank_i, (_, row) in enumerate(ranked.iterrows(), start=1):
        card = _row_to_card(row)
        rating_delta = round(card["avg_rating"] - target_rating, 2)
        sent_delta = round(card["positive_pct"] - target_pos_pct, 1)
        reasons: List[str] = ["Same category"]
        if rating_delta > 0.05:
            reasons.append(f"+{rating_delta:.2f}★ higher rating")
        if sent_delta > 1.0:
            reasons.append(f"+{sent_delta:.1f}% positive sentiment")
        if card["total_reviews"] > target_rev_count:
            reasons.append("Higher review volume")
        if card["price"] < target_price * 0.9:
            reasons.append("Lower catalog price")
        if len(reasons) == 1:
            reasons.append("Strong overall rating & volume balance")

        alternatives.append({
            "rank": rank_i,
            "product": card,
            "hero_score": round(float(row["_hero_score"]), 4),
            "similarity_score": round(float(row["_sim"]), 4),
            "rating_delta": rating_delta,
            "sentiment_delta_pct": sent_delta,
            "why_recommended": reasons,
        })

    return {
        "target_product": target_card,
        "alternatives": alternatives,
    }
