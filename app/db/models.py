"""
SQLAlchemy ORM Models for E-CIE.

1. Existing Amazon Reviews Warehouse tables (mapped faithfully to `ecie_fastapi_db`
   without adding breaking constraints to existing 3.1M-row data):
   - `Store` (`stores`)
   - `ReviewerUser` (`users` — Amazon reviewers, NOT platform login accounts)
   - `Product` (`products`)
   - `Review` (`reviews`)
   - `ReviewText` (`review_text`)

2. Unified Three-Role Authentication & Session tables:
   - `Account` (`accounts`, aliased as `MerchantAccount` for backward compatibility)
   - `AuthSession` (`auth_sessions`)
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.roles import UserRole
from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ==============================================================================
# 1. Existing Warehouse Tables (Non-Destructive Mapping)
# ==============================================================================
class Store(Base):
    """Amazon storefront / merchant brand metadata (500 rows in warehouse)."""

    __tablename__ = "stores"

    store_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    store_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class ReviewerUser(Base):
    """Amazon reviewer profile (228,120 rows). Distinct from Account."""

    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    total_reviews: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    avg_rating_given: Mapped[Optional[Decimal]] = mapped_column(Numeric(4, 2), nullable=True)
    total_helpful_votes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    first_review_timestamp: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    last_review_timestamp: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)


class Product(Base):
    """Product catalog entity (952,468 rows)."""

    __tablename__ = "products"

    parent_asin: Mapped[str] = mapped_column(String(50), primary_key=True)
    product_title: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    main_category: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    price: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    store_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)


class Review(Base):
    """Review metadata table (3,100,000 rows)."""

    __tablename__ = "reviews"
    __table_args__ = (
        Index("idx_reviews_rating", "rating"),
        Index("idx_reviews_sentiment", "sentiment"),
        Index("idx_reviews_parent_asin", "parent_asin"),
        Index("idx_reviews_user_id", "user_id"),
    )

    review_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    parent_asin: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    rating: Mapped[Optional[Decimal]] = mapped_column(Numeric(3, 1), nullable=True)
    sentiment: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    timestamp: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    helpful_vote: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    verified_purchase: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)


class ReviewText(Base):
    """Review headline and body content table (3,100,000 rows)."""

    __tablename__ = "review_text"

    review_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    review_title: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    review_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


# ==============================================================================
# 2. Unified Three-Role Authentication & Session Tables
# ==============================================================================
class Account(Base):
    """Platform login account for ADMIN, MERCHANT, or CUSTOMER users."""

    __tablename__ = "accounts"
    __table_args__ = (
        Index("ix_accounts_store_id", "store_id"),
        Index("ix_accounts_role", "role"),
        CheckConstraint(
            "role IN ('ADMIN', 'MERCHANT', 'CUSTOMER')",
            name="valid_role",
        ),
        CheckConstraint(
            "(role = 'MERCHANT' AND store_id IS NOT NULL) "
            "OR (role IN ('ADMIN', 'CUSTOMER') AND store_id IS NULL)",
            name="role_store_scope",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=UserRole.CUSTOMER.value,
        server_default=UserRole.CUSTOMER.value,
    )
    store_id: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        ForeignKey("stores.store_id", ondelete="SET NULL"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    store: Mapped[Optional[Store]] = relationship("Store", lazy="joined")
    sessions: Mapped[List["AuthSession"]] = relationship(
        "AuthSession",
        back_populates="account",
        cascade="all, delete-orphan",
    )


# Backwards-compatibility alias during three-role transition
MerchantAccount = Account


class AuthSession(Base):
    """Server-side revocable authentication session (stores SHA-256 token hash only)."""

    __tablename__ = "auth_sessions"
    __table_args__ = (
        Index("ix_auth_sessions_account_id", "account_id"),
        Index("ix_auth_sessions_expires_at", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    account_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    account: Mapped[Account] = relationship("Account", back_populates="sessions")
