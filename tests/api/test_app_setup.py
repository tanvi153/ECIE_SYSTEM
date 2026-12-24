"""
Phase 3 Tests: FastAPI Application Setup, Health Checks, OpenAPI, CORS & Error Handling.
"""

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.main import create_app


@pytest.fixture()
def client():
    settings = Settings(app_env="testing", debug=False, analytics_data_mode="auto")
    app = create_app(settings=settings)

    class EchoPayload(BaseModel):
        count: int

    @app.post("/api/v1/_test/validate")
    async def _validate_test(payload: EchoPayload):
        return {"count": payload.count}

    @app.get("/api/v1/_test/app-error")
    async def _app_error_test():
        raise NotFoundError("Sample resource missing.")

    @app.get("/api/v1/_test/boom")
    async def _boom_test():
        raise RuntimeError("sensitive internal detail")

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_root_health_endpoint(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    assert resp.headers.get("X-Request-ID")


def test_api_v1_health_endpoint(client: TestClient):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["environment"] == "testing"
    assert "version" in body and "timestamp" in body


def test_request_id_echoed_when_provided(client: TestClient):
    resp = client.get("/health", headers={"X-Request-ID": "trace-abc-123"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "trace-abc-123"


def test_readiness_endpoint_ready_with_live_or_mocked_db(client: TestClient):
    with patch(
        "app.api.v1.endpoints.health.check_database_connectivity",
        return_value={"status": "ok"},
    ):
        resp = client.get("/api/v1/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"]["status"] == "ok"
    assert body["checks"]["sentiment_model"]["status"] == "ok"
    assert body["checks"]["recommender_model"]["status"] == "ok"


def test_readiness_endpoint_503_when_db_required_and_down():
    settings = Settings(app_env="testing", analytics_data_mode="database")
    app = create_app(settings=settings)
    with TestClient(app) as test_client:
        with patch(
            "app.api.v1.endpoints.health.check_database_connectivity",
            return_value={"status": "unavailable", "detail": "OperationalError"},
        ):
            resp = test_client.get("/api/v1/health/ready")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"]["status"] == "unavailable"


def test_readiness_endpoint_503_when_models_missing(tmp_path: Path):
    settings = Settings(
        app_env="testing",
        analytics_data_mode="snapshot",
        models_dir=tmp_path,
    )
    app = create_app(settings=settings)
    with TestClient(app) as test_client:
        with patch(
            "app.api.v1.endpoints.health.check_database_connectivity",
            return_value={"status": "unavailable"},
        ):
            resp = test_client.get("/api/v1/health/ready")
    assert resp.status_code == 503
    assert resp.json()["checks"]["sentiment_model"]["status"] == "missing"


def test_openapi_and_docs_available(client: TestClient):
    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    spec = openapi.json()
    assert "/health" in spec["paths"]
    assert "/api/v1/health" in spec["paths"]
    assert "/api/v1/health/ready" in spec["paths"]

    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200


def test_cors_allows_configured_origin(client: TestClient):
    resp = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:8000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:8000"


def test_centralized_404_error_format(client: TestClient):
    resp = client.get("/api/v1/does-not-exist")
    assert resp.status_code == 404
    err = resp.json()["error"]
    assert err["code"] == "not_found"
    assert err["request_id"] == resp.headers["X-Request-ID"]


def test_centralized_app_exception_format(client: TestClient):
    resp = client.get("/api/v1/_test/app-error")
    assert resp.status_code == 404
    err = resp.json()["error"]
    assert err["code"] == "not_found"
    assert err["message"] == "Sample resource missing."


def test_centralized_validation_error_format(client: TestClient):
    resp = client.post("/api/v1/_test/validate", json={"count": "not-an-int"})
    assert resp.status_code == 422
    err = resp.json()["error"]
    assert err["code"] == "validation_error"
    assert isinstance(err["details"], list) and len(err["details"]) == 1


def test_unhandled_exception_does_not_leak_internal_details(client: TestClient):
    resp = client.get("/api/v1/_test/boom")
    assert resp.status_code == 500
    body = resp.json()
    assert body["error"]["code"] == "internal_server_error"
    assert "sensitive internal detail" not in resp.text
    assert resp.headers.get("X-Request-ID")


def test_settings_production_requires_secret_key():
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(app_env="production", secret_key="short", _env_file=None)


def test_settings_cors_and_database_url():
    s = Settings(
        db_user="tester",
        db_pass="p@ss word",
        db_host="db.local",
        db_port=5433,
        db_name="custom_db",
        cors_origins="http://a.test, http://b.test ",
        _env_file=None,
    )
    assert s.cors_origins_list == ["http://a.test", "http://b.test"]
    assert s.database_url == "postgresql+psycopg2://tester:p%40ss+word@db.local:5433/custom_db"
