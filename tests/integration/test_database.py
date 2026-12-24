"""
Phase 4 Integration Tests: SQLAlchemy ORM Models, Sessions, Transactions & Alembic.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid

import pytest
from sqlalchemy import event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.base import Base
from app.db.models import (
    AuthSession,
    MerchantAccount,
    Product,
    Review,
    ReviewerUser,
    ReviewText,
    Store,
)
from app.db.session import build_engine, check_db_connectivity, get_engine, session_scope


@pytest.fixture()
def sqlite_session_factory():
    """Creates an isolated in-memory SQLite DB with foreign keys enabled."""
    engine = build_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        yield factory
    finally:
        engine.dispose()


def test_orm_warehouse_and_auth_models_roundtrip(sqlite_session_factory):
    """Verifies all 7 ORM models persist, relate, and load cleanly."""
    with session_scope(sqlite_session_factory) as session:
        session.add(Store(store_id=1, store_name="Anker Direct"))
        session.add(
            ReviewerUser(
                user_id="REV1",
                total_reviews=10,
                avg_rating_given=Decimal("4.50"),
                total_helpful_votes=3,
                first_review_timestamp=1600000000000,
                last_review_timestamp=1700000000000,
            )
        )
        session.add(
            Product(
                parent_asin="B000TEST01",
                product_title="USB-C Charger",
                category="Electronics",
                main_category="Electronics",
                price=Decimal("29.99"),
                store_id=1,
            )
        )
        session.add(
            Review(
                review_id=1001,
                parent_asin="B000TEST01",
                user_id="REV1",
                rating=Decimal("5.0"),
                sentiment="positive",
                timestamp=1700000000000,
                helpful_vote=2,
                verified_purchase=True,
                category="Electronics",
            )
        )
        session.add(
            ReviewText(
                review_id=1001,
                review_title="Fast charging",
                review_text="Works reliably every day.",
            )
        )

    with session_scope(sqlite_session_factory) as session:
        account = MerchantAccount(
            username="anker_admin",
            email="anker@example.com",
            full_name="Anker Manager",
            password_hash="hashed-value-placeholder",
            role="merchant",
            store_id=1,
        )
        session.add(account)
        session.flush()

        auth_sess = AuthSession(
            id=uuid.uuid4(),
            account_id=account.id,
            token_hash="a" * 64,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        )
        session.add(auth_sess)

    with session_scope(sqlite_session_factory) as session:
        fetched = session.query(MerchantAccount).filter_by(username="anker_admin").one()
        assert fetched.store is not None and fetched.store.store_name == "Anker Direct"
        assert len(fetched.sessions) == 1
        assert fetched.role == "merchant"


def test_session_scope_rolls_back_on_error(sqlite_session_factory):
    """Confirms failed transactions roll back without partial writes."""
    with pytest.raises(IntegrityError):
        with session_scope(sqlite_session_factory) as session:
            session.add(
                MerchantAccount(
                    username="dup_user",
                    email="dup1@example.com",
                    full_name="First",
                    password_hash="hash1",
                )
            )
            session.flush()
            session.add(
                MerchantAccount(
                    username="dup_user",
                    email="dup2@example.com",
                    full_name="Second",
                    password_hash="hash2",
                )
            )

    with session_scope(sqlite_session_factory) as session:
        assert session.query(MerchantAccount).count() == 0


def test_auth_session_cascades_on_account_delete(sqlite_session_factory):
    """Confirms deleting a merchant account cascades to its auth_sessions."""
    with session_scope(sqlite_session_factory) as session:
        acc = MerchantAccount(
            username="temp_merchant",
            email="temp@example.com",
            full_name="Temp",
            password_hash="hash",
        )
        session.add(acc)
        session.flush()
        session.add(
            AuthSession(
                account_id=acc.id,
                token_hash="b" * 64,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
        )

    with session_scope(sqlite_session_factory) as session:
        acc = session.query(MerchantAccount).filter_by(username="temp_merchant").one()
        session.delete(acc)

    with session_scope(sqlite_session_factory) as session:
        assert session.query(AuthSession).count() == 0


def test_live_postgres_isolated_schema_and_preserved_data():
    """Verifies ecie_fastapi_db has Alembic migrations applied and all 3.1M rows intact."""
    settings = get_settings()
    engine = get_engine()
    if check_db_connectivity(engine)["status"] != "ok":
        pytest.skip("PostgreSQL offline.")

    with engine.connect() as conn:
        db_name = conn.execute(text("SELECT current_database();")).scalar()
        assert db_name == settings.db_name == "ecie_fastapi_db"

        inspector = inspect(conn)
        tables = set(inspector.get_table_names(schema="public"))
        expected_tables = {
            "stores",
            "users",
            "products",
            "reviews",
            "review_text",
            "merchant_accounts",
            "auth_sessions",
            "alembic_version",
        }
        assert expected_tables.issubset(tables)

        views = set(inspector.get_view_names(schema="public"))
        expected_views = {
            "v_cleaned_reviews",
            "v_powerbi_category_store",
            "v_powerbi_rating_trends",
            "v_powerbi_price_vs_rating",
        }
        assert expected_views.issubset(views)

        version = conn.execute(text("SELECT version_num FROM alembic_version;")).scalar()
        assert version == "0002_merchant_auth"

        assert conn.execute(text("SELECT count(*) FROM stores;")).scalar() == 500
        assert conn.execute(text("SELECT count(*) FROM users;")).scalar() == 228120
        assert conn.execute(text("SELECT count(*) FROM products;")).scalar() == 952468
        assert conn.execute(text("SELECT count(*) FROM reviews;")).scalar() == 3100000
        assert conn.execute(text("SELECT count(*) FROM review_text;")).scalar() == 3100000
