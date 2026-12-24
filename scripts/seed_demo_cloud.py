"""
Cloud Demo Database Seeder for Neon Free PostgreSQL (Idempotent & Safe).

Seeds a fresh cloud PostgreSQL database (after `alembic upgrade head`) with:
  1. The 25 monitored flagship storefronts from `data/seller_catalog_performance.csv`.
  2. Separate public-demo accounts (`demo_admin`, `demo_merchant`, `demo_customer`)
     using passwords from env vars or securely generated once at runtime.
  3. Optionally, a tiny slice of REAL products & reviews from local PostgreSQL
     so Customer Product Analysis displays real review excerpts on the free demo.

Usage:
    DATABASE_URL="postgresql+psycopg2://...neon.tech/neondb?sslmode=require" \
        python scripts/seed_demo_cloud.py

    # Optional: also copy 20 popular products x 30 real reviews (<1 MB total)
    DATABASE_URL="postgresql+psycopg2://...neon.tech/neondb?sslmode=require" \
        SOURCE_DATABASE_URL="postgresql+psycopg2://..." \
        python scripts/seed_demo_cloud.py --sample-products 20 --reviews-per-product 30
"""

import argparse
import os
import secrets
import sys
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.roles import UserRole
from app.core.security import hash_password
from app.db.models import Account, Store

PROTECTED_LOCAL_DBS = ("ecie_project_db", "ecie_fastapi_db")


def _normalize_pg_url(raw_url: str) -> str:
    if raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql+psycopg2://", 1)
    if raw_url.startswith("postgresql://"):
        return raw_url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return raw_url


def _seed_stores(session) -> dict[int, str]:
    csv_path = PROJECT_ROOT / "data" / "seller_catalog_performance.csv"
    df = pd.read_csv(csv_path, usecols=["store_id", "store_name"]).drop_duplicates()
    store_map: dict[int, str] = {}
    for _, row in df.sort_values("store_id").iterrows():
        sid = int(row["store_id"])
        sname = str(row["store_name"]).strip()
        existing = session.query(Store).filter(Store.store_id == sid).first()
        if existing is None:
            session.add(Store(store_id=sid, store_name=sname))
        else:
            existing.store_name = sname
        store_map[sid] = sname
    session.commit()
    return store_map


def _upsert_account(
    session,
    *,
    username: str,
    email: str,
    full_name: str,
    role: UserRole,
    store_id: Optional[int],
    password: str,
) -> tuple[str, bool]:
    existing = session.query(Account).filter(Account.username == username).first()
    if existing is not None:
        return "exists", False
    session.add(
        Account(
            username=username,
            email=email,
            full_name=full_name,
            role=role.value,
            store_id=store_id,
            password_hash=hash_password(password),
            is_active=True,
        )
    )
    session.commit()
    return "created", True


def _copy_real_review_slice(
    source_url: str,
    target_engine,
    *,
    sample_products: int,
    reviews_per_product: int,
) -> None:
    src_engine = create_engine(_normalize_pg_url(source_url))
    try:
        with src_engine.connect() as src:
            top_asins = [
                r[0]
                for r in src.execute(
                    text("""
                        SELECT r.parent_asin
                        FROM reviews r
                        JOIN products p ON p.parent_asin = r.parent_asin
                        GROUP BY r.parent_asin
                        ORDER BY COUNT(*) DESC
                        LIMIT :limit;
                    """),
                    {"limit": sample_products},
                ).all()
            ]
            if not top_asins:
                print("No source ASINs found; skipping review sample copy.")
                return

            products = src.execute(
                text("""
                    SELECT parent_asin, product_title, category, main_category, price, store_id
                    FROM products
                    WHERE parent_asin = ANY(:asins);
                """),
                {"asins": top_asins},
            ).mappings().all()

            review_rows = []
            text_rows = []
            for asin in top_asins:
                for sent in ("positive", "negative"):
                    rows = src.execute(
                        text("""
                            SELECT
                                r.review_id, r.parent_asin, r.user_id, r.rating, r.sentiment,
                                r.timestamp, r.helpful_vote, r.verified_purchase, r.category,
                                rt.review_title, rt.review_text
                            FROM reviews r
                            JOIN review_text rt ON r.review_id = rt.review_id
                            WHERE r.parent_asin = :asin AND r.sentiment = :sent
                            ORDER BY r.helpful_vote DESC NULLS LAST, r.timestamp DESC NULLS LAST
                            LIMIT :per_sent;
                        """),
                        {"asin": asin, "sent": sent, "per_sent": max(1, reviews_per_product // 2)},
                    ).mappings().all()
                    for rv in rows:
                        review_rows.append({
                            "review_id": rv["review_id"],
                            "parent_asin": rv["parent_asin"],
                            "user_id": rv["user_id"],
                            "rating": rv["rating"],
                            "sentiment": rv["sentiment"],
                            "timestamp": rv["timestamp"],
                            "helpful_vote": rv["helpful_vote"],
                            "verified_purchase": rv["verified_purchase"],
                            "category": rv["category"],
                        })
                        text_rows.append({
                            "review_id": rv["review_id"],
                            "review_title": rv["review_title"],
                            "review_text": rv["review_text"],
                        })

        with target_engine.begin() as dst:
            for p in products:
                dst.execute(
                    text("""
                        INSERT INTO products (parent_asin, product_title, category, main_category, price, store_id)
                        VALUES (:parent_asin, :product_title, :category, :main_category, :price, :store_id)
                        ON CONFLICT (parent_asin) DO NOTHING;
                    """),
                    dict(p),
                )
            for rv in review_rows:
                dst.execute(
                    text("""
                        INSERT INTO reviews (review_id, parent_asin, user_id, rating, sentiment, timestamp, helpful_vote, verified_purchase, category)
                        VALUES (:review_id, :parent_asin, :user_id, :rating, :sentiment, :timestamp, :helpful_vote, :verified_purchase, :category)
                        ON CONFLICT (review_id) DO NOTHING;
                    """),
                    rv,
                )
            for rt in text_rows:
                dst.execute(
                    text("""
                        INSERT INTO review_text (review_id, review_title, review_text)
                        VALUES (:review_id, :review_title, :review_text)
                        ON CONFLICT (review_id) DO NOTHING;
                    """),
                    rt,
                )
        print(f"Copied {len(products)} real products and {len(review_rows)} real review excerpts into cloud DB.")
    finally:
        src_engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Neon Free PostgreSQL with E-CIE demo data.")
    parser.add_argument("--allow-local", action="store_true", help="Allow targeting local ecie_* databases.")
    parser.add_argument("--sample-products", type=int, default=0, help="Copy top N real products (requires SOURCE_DATABASE_URL).")
    parser.add_argument("--reviews-per-product", type=int, default=30, help="Real reviews per product (split pos/neg).")
    args = parser.parse_args()

    target_url = os.getenv("DATABASE_URL", "").strip()
    if not target_url:
        raise SystemExit("ERROR: Set DATABASE_URL pointing to your Neon PostgreSQL database.")
    norm_url = _normalize_pg_url(target_url)

    if not args.allow_local and any(name in norm_url for name in PROTECTED_LOCAL_DBS):
        raise SystemExit(
            "REFUSED: Target DATABASE_URL matches a local database (ecie_project_db / ecie_fastapi_db). "
            "Use your Neon cloud DATABASE_URL or pass --allow-local explicitly."
        )

    engine = create_engine(norm_url, pool_pre_ping=True)
    SessionLocal = sessionmaker(bind=engine)

    with SessionLocal() as session:
        stores = _seed_stores(session)
        print(f"Synced {len(stores)} monitored storefronts.")

        first_store_id = min(stores.keys())
        admin_pwd = os.getenv("DEMO_ADMIN_PASSWORD") or f"DemoAdmin-{secrets.token_urlsafe(12)}"
        merchant_pwd = os.getenv("DEMO_MERCHANT_PASSWORD") or f"DemoMerch-{secrets.token_urlsafe(12)}"
        customer_pwd = os.getenv("DEMO_CUSTOMER_PASSWORD") or f"DemoShop-{secrets.token_urlsafe(12)}"

        specs = [
            ("demo_admin", "demo_admin@ecie.demo", "Demo Administrator", UserRole.ADMIN, None, admin_pwd),
            ("demo_merchant", "demo_merchant@ecie.demo", f"Demo Merchant ({stores[first_store_id]})", UserRole.MERCHANT, first_store_id, merchant_pwd),
            ("demo_customer", "demo_customer@ecie.demo", "Demo Shopper", UserRole.CUSTOMER, None, customer_pwd),
        ]

        print("\nDemo Accounts (passwords are NOT saved to Git):")
        for username, email, full_name, role, store_id, pwd in specs:
            status, created = _upsert_account(
                session,
                username=username,
                email=email,
                full_name=full_name,
                role=role,
                store_id=store_id,
                password=pwd,
            )
            if created:
                print(f"  [CREATED] {role.value:8s} | {username:14s} | password={pwd}")
            else:
                print(f"  [EXISTS]  {role.value:8s} | {username:14s} | (password unchanged)")

    if args.sample_products > 0:
        src_url = os.getenv("SOURCE_DATABASE_URL", "").strip()
        if not src_url:
            raise SystemExit("ERROR: --sample-products requires SOURCE_DATABASE_URL to read real reviews.")
        _copy_real_review_slice(
            src_url,
            engine,
            sample_products=args.sample_products,
            reviews_per_product=args.reviews_per_product,
        )

    engine.dispose()
    print("\nCloud demo seed complete!")


if __name__ == "__main__":
    main()
