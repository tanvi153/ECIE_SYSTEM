"""
Phase B Tests: Customer Self-Service Registration, Privilege-Escalation Defense,
Rate Limiting on Registration & Strict Three-Role RBAC Enforcement.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.deps import get_db
from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models import Account, Store
from app.main import create_app


def _build_client(login_limit: int = 10):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fks(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with factory() as seed:
        seed.add(Store(store_id=1, store_name="Anker Direct"))
        seed.add_all([
            Account(
                username="admin_b",
                email="admin_b@ecie.test",
                full_name="Admin B",
                password_hash=hash_password("AdminPass#123"),
                role="ADMIN",
                store_id=None,
            ),
            Account(
                username="merchant_b",
                email="merchant_b@ecie.test",
                full_name="Merchant B",
                password_hash=hash_password("MerchantPass#123"),
                role="MERCHANT",
                store_id=1,
            ),
        ])
        seed.commit()

    settings = Settings(
        app_env="testing",
        debug=False,
        analytics_data_mode="snapshot",
        database_url_override="sqlite:///:memory:",
        cookie_secure=False,
        rate_limit_enabled=True,
        login_rate_limit_per_min=login_limit,
        api_rate_limit_per_min=20,
    )
    app = create_app(settings=settings)

    def _override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return app, engine


def test_customer_registration_happy_path_and_duplicates():
    app, engine = _build_client()
    try:
        with TestClient(app) as client:
            reg_page = client.get("/register")
            assert reg_page.status_code == 200
            assert "Create Account" in reg_page.text

            resp = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Alex Shopper",
                    "username": "Alex_Shopper",
                    "email": "Alex@Example.com",
                    "password": "StrongShopper#123",
                },
            )
            assert resp.status_code == 201
            body = resp.json()
            assert body["user"]["role"] == "CUSTOMER"
            assert body["user"]["store_id"] is None
            assert body["user"]["username"] == "alex_shopper"
            assert body["user"]["email"] == "alex@example.com"
            assert body["redirect_to"] == "/customer/home"
            assert "httponly" in resp.headers.get("set-cookie", "").lower()

            # Duplicate username -> 409
            dup_u = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Copy",
                    "username": "alex_shopper",
                    "email": "other@example.com",
                    "password": "StrongShopper#123",
                },
            )
            assert dup_u.status_code == 409

            # Duplicate email -> 409
            dup_e = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Copy",
                    "username": "other_user",
                    "email": "alex@example.com",
                    "password": "StrongShopper#123",
                },
            )
            assert dup_e.status_code == 409
    finally:
        engine.dispose()


def test_registration_blocks_privilege_escalation_and_invalid_input():
    app, engine = _build_client()
    try:
        with TestClient(app) as client:
            # extra="forbid" blocks injecting role or store_id
            esc_role = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Hacker",
                    "username": "hacker1",
                    "email": "h1@example.com",
                    "password": "StrongPassword#1",
                    "role": "ADMIN",
                },
            )
            assert esc_role.status_code == 422

            esc_store = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Hacker",
                    "username": "hacker2",
                    "email": "h2@example.com",
                    "password": "StrongPassword#1",
                    "store_id": 1,
                },
            )
            assert esc_store.status_code == 422

            # Bad username & short password
            assert client.post(
                "/api/v1/auth/register",
                json={"full_name": "Bad", "username": "a!", "email": "b@ex.com", "password": "StrongPassword#1"},
            ).status_code == 422
            assert client.post(
                "/api/v1/auth/register",
                json={"full_name": "Bad", "username": "valid_u", "email": "b@ex.com", "password": "short"},
            ).status_code == 422
    finally:
        engine.dispose()


def test_customer_and_admin_cannot_access_merchant_ai_tools():
    app, engine = _build_client()
    try:
        with TestClient(app) as client:
            # Register customer
            assert client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Shopper One",
                    "username": "shopper_one",
                    "email": "s1@example.com",
                    "password": "StrongPassword#1",
                },
            ).status_code == 201

            for path in [
                "/api/v1/admin/overview",
                "/api/v1/analytics/dashboard",
                "/api/v1/sentiment/presets",
                "/api/v1/audit/sample",
                "/api/v1/recommendations/catalog",
            ]:
                assert client.get(path).status_code == 403, f"CUSTOMER must be blocked from {path}"

            # Admin must also be blocked from merchant-only AI tools
            client.post("/api/v1/auth/logout")
            assert client.post(
                "/api/v1/auth/login",
                json={"identifier": "admin_b", "password": "AdminPass#123"},
            ).status_code == 200
            for path in [
                "/api/v1/sentiment/presets",
                "/api/v1/audit/sample",
                "/api/v1/recommendations/catalog",
            ]:
                assert client.get(path).status_code == 403, f"ADMIN must be blocked from merchant tool {path}"
    finally:
        engine.dispose()


def test_registration_rate_limit():
    app, engine = _build_client(login_limit=2)
    try:
        with TestClient(app) as client:
            for i in range(2):
                r = client.post(
                    "/api/v1/auth/register",
                    json={
                        "full_name": f"User {i}",
                        "username": f"rl_user_{i}",
                        "email": f"rl{i}@example.com",
                        "password": "StrongPassword#1",
                    },
                )
                assert r.status_code == 201

            blocked = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "User 2",
                    "username": "rl_user_2",
                    "email": "rl2@example.com",
                    "password": "StrongPassword#1",
                },
            )
            assert blocked.status_code == 429
    finally:
        engine.dispose()
