"""E2E tests for HTTP routing, health endpoints, and core API behaviour.

Tests run against the full FastAPI application (via TestClient) and do not
require an external database.  DB is disabled by default via conftest.py.
"""

from app.views import app
from fastapi.testclient import TestClient

# ---------------------------------------------------------------------------
# Health checks
# ---------------------------------------------------------------------------


class TestHealthEndpoints:
    def test_root_health_returns_ok(self):
        with TestClient(app) as client:
            response = client.get("/health")
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert payload["checks"]["app"]["status"] == "ok"
        assert payload["checks"]["database"]["status"] == "skipped"
        assert payload["checks"]["storage"]["status"] == "ok"

    def test_api_prefixed_health_returns_ok(self):
        with TestClient(app) as client:
            response = client.get("/api/health")
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert "checks" in payload

    def test_api_prefixed_health_ready_alias_returns_ok(self):
        with TestClient(app) as client:
            response = client.get("/api/health/ready")
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert payload["checks"]["database"]["status"] == "skipped"

    def test_api_prefixed_health_live_returns_ok(self):
        with TestClient(app) as client:
            response = client.get("/api/health/live")
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert list(payload["checks"].keys()) == ["app"]

    def test_health_content_type_is_json(self):
        with TestClient(app) as client:
            response = client.get("/health")
        assert "application/json" in response.headers["content-type"]


# ---------------------------------------------------------------------------
# OpenAPI schema
# ---------------------------------------------------------------------------


class TestOpenAPI:
    def test_openapi_json_reachable(self):
        with TestClient(app) as client:
            response = client.get("/api/openapi.json")
        assert response.status_code == 200
        data = response.json()
        assert "openapi" in data
        assert "paths" in data


# ---------------------------------------------------------------------------
# CORS headers
# ---------------------------------------------------------------------------


class TestCORSHeaders:
    def test_cors_headers_present_for_allowed_origin(self):
        with TestClient(app) as client:
            response = client.options(
                "/health",
                headers={
                    "Origin": "http://localhost:3000",
                    "Access-Control-Request-Method": "GET",
                },
            )
        assert response.status_code in {200, 204}
        assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"
        assert "access-control-allow-methods" in response.headers
