"""
Phase A Tests: Three-Role Unified Account Model, Check Constraints & Live Migration.
"""

import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.roles import UserRole, home_path_for_role, normalize_role
from app.db.base import Base
from app.db.models import Account, Store
from app.db.session import build_engine, check_db_connectivity, get_engine, session_scope


@pytest.fixture()
def role_db():
    engine = build_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_fks(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with session_scope(factory) as s:
        s.add(Store(store_id=1, store_name="Anker Direct"))
    try:
        yield factory
    finally:
        engine.dispose()


def test_role_enum_and_normalization():
    assert normalize_role("admin") == "ADMIN"
    assert normalize_role("MERCHANT") == "MERCHANT"
    assert normalize_role(UserRole.CUSTOMER) == "CUSTOMER"
    assert home_path_for_role("CUSTOMER") == "/customer/home"
    with pytest.raises(ValueError):
        normalize_role("SUPERUSER")


def test_account_role_store_check_constraints(role_db):
    # Valid: ADMIN (store_id=None), MERCHANT (store_id=1), CUSTOMER (store_id=None)
    with session_scope(role_db) as s:
        s.add(Account(username="adm", email="a@t.io", full_name="A", password_hash="h", role="ADMIN", store_id=None))
        s.add(Account(username="mer", email="m@t.io", full_name="M", password_hash="h", role="MERCHANT", store_id=1))
        s.add(Account(username="cus", email="c@t.io", full_name="C", password_hash="h", role="CUSTOMER", store_id=None))

    # Invalid role blocked
    with pytest.raises(IntegrityError):
        with session_scope(role_db) as s:
            s.add(Account(username="bad1", email="b1@t.io", full_name="B", password_hash="h", role="OWNER", store_id=None))

    # MERCHANT without store_id blocked
    with pytest.raises(IntegrityError):
        with session_scope(role_db) as s:
            s.add(Account(username="bad2", email="b2@t.io", full_name="B", password_hash="h", role="MERCHANT", store_id=None))

    # CUSTOMER with store_id blocked
    with pytest.raises(IntegrityError):
        with session_scope(role_db) as s:
            s.add(Account(username="bad3", email="b3@t.io", full_name="B", password_hash="h", role="CUSTOMER", store_id=1))

    # ADMIN with store_id blocked
    with pytest.raises(IntegrityError):
        with session_scope(role_db) as s:
            s.add(Account(username="bad4", email="b4@t.io", full_name="B", password_hash="h", role="ADMIN", store_id=1))


def test_live_postgres_0003_migration_preserved_accounts():
    engine = get_engine()
    if check_db_connectivity(engine)["status"] != "ok":
        pytest.skip("PostgreSQL offline.")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version;")).scalar() == "0003_three_role_accounts"
        counts = dict(conn.execute(text("SELECT role, count(*) FROM accounts GROUP BY role;")).fetchall())
        assert counts.get("ADMIN", 0) == 1
        assert counts.get("MERCHANT", 0) == 25
