"""Tests for deterministic middleware composition and request correlation."""

from __future__ import annotations

import logging
from typing import Any, cast

import pytest
from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware
from starlette.testclient import TestClient

from app.bootstrap.factory import create_app
from app.bootstrap.middleware import EXECUTION_ORDER, MiddlewareLayer, configure_middleware
from app.config import AppSettings
from app.core.core_middleware.http_security_middleware import (
    register_http_logging_middleware,
    register_request_id_middleware,
)


def _middleware_names(app: FastAPI) -> list[str]:
    names: list[str] = []
    for middleware in app.user_middleware:
        middleware_cls = cast(type[Any], middleware.cls)
        if middleware_cls is CORSMiddleware:
            names.append(MiddlewareLayer.CORS.value)
            continue
        dispatch = middleware.kwargs.get("dispatch")
        dispatch_name = getattr(dispatch, "__name__", None)
        names.append(dispatch_name if isinstance(dispatch_name, str) else middleware_cls.__name__)
    return names


class TestMiddlewareOrder:
    def test_execution_order_is_explicit(self) -> None:
        settings = AppSettings(RATE_LIMIT_ENABLED=True, CORS_ALLOWED_ORIGINS="http://example.com")
        app = create_app(settings)

        assert _middleware_names(app) == [
            "request_id_middleware",
            "cors",
            "http_logging_middleware",
            "security_headers_middleware",
            "request_size_middleware",
            "rate_limit_middleware",
            "message_language_middleware",
        ]

    def test_disabled_middleware_core_only_keeps_independent_layers(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("MIDDLEWARE_ENABLED", "false")
        app = FastAPI()
        configure_middleware(app, AppSettings(CORS_ALLOWED_ORIGINS="http://example.com"))

        assert _middleware_names(app) == ["cors", "message_language_middleware"]

    def test_execution_order_constant_is_outermost_first(self) -> None:
        assert EXECUTION_ORDER[0] is MiddlewareLayer.REQUEST_ID
        assert EXECUTION_ORDER.index(MiddlewareLayer.REQUEST_ID) < EXECUTION_ORDER.index(MiddlewareLayer.HTTP_LOGGING)
        assert EXECUTION_ORDER.index(MiddlewareLayer.HTTP_LOGGING) < EXECUTION_ORDER.index(MiddlewareLayer.RATE_LIMIT)


class TestRequestId:
    def test_valid_request_id_is_echoed(self) -> None:
        app = FastAPI()
        register_request_id_middleware(app)

        @app.get("/ping")
        async def ping() -> dict[str, bool]:
            return {"ok": True}

        response = TestClient(app).get("/ping", headers={"X-Request-ID": "client-request-123"})

        assert response.headers["X-Request-ID"] == "client-request-123"

    def test_unsafe_request_id_is_replaced(self) -> None:
        app = FastAPI()
        register_request_id_middleware(app)

        @app.get("/ping")
        async def ping() -> dict[str, bool]:
            return {"ok": True}

        response = TestClient(app).get("/ping", headers={"X-Request-ID": "bad id with spaces"})

        assert response.headers["X-Request-ID"] != "bad id with spaces"


class TestRejectedRequests:
    def test_rejected_request_keeps_correlation_and_security_headers(self, caplog: pytest.LogCaptureFixture) -> None:
        settings = AppSettings(
            HTTP_REQUEST_LOGGING_ENABLED=True,
            HTTP_RESPONSE_LOGGING_ENABLED=True,
            MAX_REQUEST_SIZE_BYTES=10,
        )
        app = create_app(settings)
        caplog.set_level(logging.INFO, logger="app_logger")
        app_logger = logging.getLogger("app_logger")
        app_logger.addHandler(caplog.handler)

        try:
            with TestClient(app) as client:
                response = client.post(
                    "/health?token=super-secret",
                    content=b"x" * 100,
                    headers={"X-Request-ID": "rejected-123", "Origin": "http://localhost:3000"},
                )
        finally:
            app_logger.removeHandler(caplog.handler)

        assert response.status_code == 413
        assert response.headers["X-Request-ID"] == "rejected-123"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
        assert "rejected-123" in caplog.text
        assert "rejected by size limit" in caplog.text
        assert "super-secret" not in caplog.text


class TestCorsPreflight:
    def test_preflight_is_answered_with_cors_headers(self) -> None:
        app = create_app(AppSettings(CORS_ALLOWED_ORIGINS="http://localhost:3000"))

        with TestClient(app) as client:
            response = client.options(
                "/health",
                headers={
                    "Origin": "http://localhost:3000",
                    "Access-Control-Request-Method": "GET",
                },
            )

        assert response.status_code in {200, 204}
        assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
        assert "Access-Control-Allow-Methods" in response.headers
        assert "X-Request-ID" in response.headers


class TestUnhandledExceptions:
    def test_unhandled_exception_is_logged_and_returns_500(self, caplog: pytest.LogCaptureFixture) -> None:
        app = FastAPI()
        register_http_logging_middleware(
            app,
            enabled=True,
            request_logging_enabled=False,
            response_logging_enabled=False,
            fault_logging_enabled=True,
        )
        register_request_id_middleware(app)

        @app.get("/boom")
        async def boom() -> None:
            raise ValueError("intentional")

        caplog.set_level(logging.ERROR, logger="app_logger")
        client = TestClient(app, raise_server_exceptions=False)
        response = client.get("/boom", headers={"X-Request-ID": "fault-123"})

        assert response.status_code == 500
        assert "HTTP failure GET /boom" in caplog.text
        assert "fault-123" in caplog.text
