"""
Phase 8 Tests: Security Headers, Rate Limiting, CSRF Origin Protection & Tightened CORS.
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
from app.db.models import MerchantAccount, Store
from app.main import create_app


def _make_client(*, cookie_secure: bool = False, login_limit: int = 3):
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
        seed.add(
            MerchantAccount(
                username="sec_user",
                email="sec@ecie.test",
                full_name="Security Tester",
                password_hash=hash_password("StrongPass#123"),
                role="merchant",
                store_id=1,
            )
        )
        seed.commit()

    settings = Settings(
        app_env="testing",
        debug=False,
        analytics_data_mode="snapshot",
        database_url_override="sqlite:///:memory:",
        cookie_secure=cookie_secure,
        cors_origins="http://localhost:8000",
        rate_limit_enabled=True,
        login_rate_limit_per_min=login_limit,
        api_rate_limit_per_min=10,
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


def test_security_headers_and_auth_no_store():
    app, engine = _make_client(cookie_secure=False)
    try:
        with TestClient(app) as client:
            login_page = client.get("/login")
            assert login_page.status_code == 200
            assert login_page.headers["X-Content-Type-Options"] == "nosniff"
            assert login_page.headers["X-Frame-Options"] == "DENY"
            assert login_page.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
            assert "Permissions-Policy" in login_page.headers
            assert "frame-ancestors 'none'" in login_page.headers["Content-Security-Policy"]
            assert "Strict-Transport-Security" not in login_page.headers

            # Auth endpoints must not be cached
            me = client.get("/api/v1/auth/me")
            assert me.status_code == 401
            assert me.headers["Cache-Control"] == "no-store"

            # Docs route skips strict app CSP so Swagger assets render
            docs = client.get("/docs")
            assert docs.status_code == 200
            assert "Content-Security-Policy" not in docs.headers
    finally:
        engine.dispose()


def test_hsts_enabled_when_cookie_secure():
    app, engine = _make_client(cookie_secure=True)
    try:
        with TestClient(app) as client:
            resp = client.get("/health")
            assert resp.status_code == 200
            assert "max-age=31536000" in resp.headers["Strict-Transport-Security"]
    finally:
        engine.dispose()


def test_login_rate_limiting_returns_429():
    app, engine = _make_client(login_limit=3)
    try:
        with TestClient(app) as client:
            for _ in range(3):
                r = client.post(
                    "/api/v1/auth/login",
                    json={"identifier": "sec_user", "password": "wrong"},
                )
                assert r.status_code == 401

            limited = client.post(
                "/api/v1/auth/login",
                json={"identifier": "sec_user", "password": "wrong"},
            )
            assert limited.status_code == 429
            assert limited.json()["error"]["code"] == "rate_limited"
            assert int(limited.headers["Retry-After"]) >= 1
    finally:
        engine.dispose()


def test_csrf_blocks_cross_origin_cookie_mutations():
    app, engine = _make_client(login_limit=10)
    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/v1/auth/login",
                json={"identifier": "sec_user", "password": "StrongPass#123"},
            )
            assert login.status_code == 200
            token = client.cookies.get("ecie_session")

            # Cross-origin Origin header rejected
            bad_origin = client.post(
                "/api/v1/auth/logout",
                headers={"Origin": "https://evil.example.com"},
            )
            assert bad_origin.status_code == 403
            assert bad_origin.json()["error"]["code"] == "csrf_origin_mismatch"

            # Sec-Fetch-Site: cross-site rejected
            cross_site = client.post(
                "/api/v1/auth/logout",
                headers={"Sec-Fetch-Site": "cross-site"},
            )
            assert cross_site.status_code == 403

            # Explicit Bearer token bypasses cookie CSRF check cleanly
            bearer_ok = client.post(
                "/api/v1/sentiment/analyze",
                json={"text": "Great product quality!"},
                headers={
                    "Authorization": f"Bearer {token}",
                    "Origin": "https://external-client.example.com",
                },
            )
            assert bearer_ok.status_code == 200

            # Trusted Origin succeeds for cookie-authenticated logout
            ok_logout = client.post(
                "/api/v1/auth/logout",
                headers={"Origin": "http://localhost:8000"},
            )
            assert ok_logout.status_code == 200
    finally:
        engine.dispose()


def test_cors_rejects_untrusted_origin():
    app, engine = _make_client()
    try:
        with TestClient(app) as client:
            resp = client.options(
                "/api/v1/health",
                headers={
                    "Origin": "https://untrusted.example.com",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert "access-control-allow-origin" not in resp.headers
    finally:
        engine.dispose()
