"""Baseline existing E-CIE warehouse schema (non-destructive).

Uses CREATE TABLE IF NOT EXISTS / CREATE INDEX IF NOT EXISTS so existing
3.1M-row PostgreSQL data and analytical views are fully preserved while
allowing fresh databases to initialize cleanly.

Revision ID: 0001_baseline_warehouse
Revises:
Create Date: 2026-12-24
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0001_baseline_warehouse"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS stores (
            store_id BIGINT PRIMARY KEY,
            store_name TEXT
        );
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id VARCHAR(100) PRIMARY KEY,
            total_reviews INT,
            avg_rating_given NUMERIC(4, 2),
            total_helpful_votes INT,
            first_review_timestamp BIGINT,
            last_review_timestamp BIGINT
        );
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS products (
            parent_asin VARCHAR(50) PRIMARY KEY,
            product_title TEXT,
            category VARCHAR(255),
            main_category VARCHAR(255),
            price NUMERIC(10, 2),
            store_id BIGINT
        );
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS reviews (
            review_id BIGINT PRIMARY KEY,
            parent_asin VARCHAR(50),
            user_id VARCHAR(100),
            rating NUMERIC(3, 1),
            sentiment VARCHAR(20),
            timestamp BIGINT,
            helpful_vote INT,
            verified_purchase BOOLEAN,
            category VARCHAR(255)
        );
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS review_text (
            review_id BIGINT PRIMARY KEY,
            review_title TEXT,
            review_text TEXT
        );
    """)
    op.execute("CREATE INDEX IF NOT EXISTS idx_reviews_rating ON reviews(rating);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_reviews_sentiment ON reviews(sentiment);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_reviews_parent_asin ON reviews(parent_asin);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_reviews_user_id ON reviews(user_id);")


def downgrade() -> None:
    # Intentionally non-destructive: never drop pre-existing warehouse tables/data.
    pass
