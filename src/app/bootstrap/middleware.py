"""Explicit, deterministic HTTP middleware composition."""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from app.config import AppSettings
from app.core.core_messages.middleware import register_message_language_middleware
from app.core.core_middleware.http_security_middleware import (
    SecurityHeadersConfig,
    register_http_logging_middleware,
    register_rate_limit_middleware,
    register_request_id_middleware,
    register_request_size_middleware,
    register_security_headers_middleware,
)
from app.core.core_toggles import is_core_enabled

__all__ = ["EXECUTION_ORDER", "MiddlewareLayer", "configure_middleware"]


class MiddlewareLayer(StrEnum):
    """Names of middleware layers in execution order (outermost first)."""

    REQUEST_ID = "request_id"
    CORS = "cors"
    HTTP_LOGGING = "http_logging"
    SECURITY_HEADERS = "security_headers"
    REQUEST_SIZE = "request_size"
    RATE_LIMIT = "rate_limit"
    MESSAGE_LANGUAGE = "message_language"


# Starlette wraps the application so that the first entry runs first.
# Request IDs are established before logging, and logging stays outside the
# layers that can reject a request so rejections remain observable.
EXECUTION_ORDER: tuple[MiddlewareLayer, ...] = (
    MiddlewareLayer.REQUEST_ID,
    MiddlewareLayer.CORS,
    MiddlewareLayer.HTTP_LOGGING,
    MiddlewareLayer.SECURITY_HEADERS,
    MiddlewareLayer.REQUEST_SIZE,
    MiddlewareLayer.RATE_LIMIT,
    MiddlewareLayer.MESSAGE_LANGUAGE,
)


def _register_cors(app: FastAPI, settings: AppSettings, origins: list[str]) -> None:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
        allow_methods=settings.cors_allow_methods,
        allow_headers=settings.cors_allow_headers,
    )


def configure_middleware(app: FastAPI, settings: AppSettings) -> None:
    """Register middleware in a single, documented execution order.

    ``FastAPI.add_middleware`` prepends to the middleware stack, so layers are
    registered from innermost to outermost.
    """

    registrations: dict[MiddlewareLayer, Callable[[], None]] = {}
    cors_origins = settings.cors_allowed_origins

    if is_core_enabled("messages"):
        registrations[MiddlewareLayer.MESSAGE_LANGUAGE] = lambda: register_message_language_middleware(app)

    if is_core_enabled("middleware"):
        registrations[MiddlewareLayer.REQUEST_ID] = lambda: register_request_id_middleware(app)
        registrations[MiddlewareLayer.HTTP_LOGGING] = lambda: register_http_logging_middleware(
            app,
            enabled=settings.HTTP_LOGGING_ENABLED,
            request_logging_enabled=settings.HTTP_REQUEST_LOGGING_ENABLED,
            response_logging_enabled=settings.HTTP_RESPONSE_LOGGING_ENABLED,
            fault_logging_enabled=settings.HTTP_FAULT_LOGGING_ENABLED,
        )
        registrations[MiddlewareLayer.REQUEST_SIZE] = lambda: register_request_size_middleware(
            app,
            max_request_size_bytes=settings.MAX_REQUEST_SIZE_BYTES,
            max_upload_size_bytes=settings.MAX_UPLOAD_SIZE_BYTES,
        )
        registrations[MiddlewareLayer.SECURITY_HEADERS] = lambda: register_security_headers_middleware(
            app,
            SecurityHeadersConfig(
                enabled=settings.SECURITY_HEADERS_ENABLED,
                hsts_enabled=settings.SECURITY_HEADERS_HSTS_ENABLED,
                hsts_max_age=settings.SECURITY_HEADERS_HSTS_MAX_AGE,
                csp_enabled=settings.SECURITY_HEADERS_CSP_ENABLED,
                csp_directives=settings.SECURITY_HEADERS_CSP_DIRECTIVES,
                x_frame_options=settings.SECURITY_HEADERS_X_FRAME_OPTIONS,
            ),
        )
        registrations[MiddlewareLayer.RATE_LIMIT] = lambda: register_rate_limit_middleware(
            app,
            enabled=settings.RATE_LIMIT_ENABLED,
            max_requests=settings.RATE_LIMIT_MAX_REQUESTS,
            window_seconds=settings.RATE_LIMIT_WINDOW_SECONDS,
        )

    if cors_origins:
        registrations[MiddlewareLayer.CORS] = lambda: _register_cors(app, settings, cors_origins)

    for layer in reversed(EXECUTION_ORDER):
        register = registrations.get(layer)
        if register is not None:
            register()
