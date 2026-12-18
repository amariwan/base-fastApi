"""Application factory: the composition root for the FastAPI application."""

from __future__ import annotations

from fastapi import FastAPI

from app.config import AppSettings, get_app_settings
from app.core.core_logging.AppLogger import setup_logging
from app.core.core_toggles import is_core_enabled
from app.shared.errors.handlers import install_unified_exception_handlers

from .lifespan import lifespan
from .middleware import configure_middleware
from .routing import configure_routing, join_path, normalize_api_prefix

__all__ = ["create_app"]


def create_app(settings: AppSettings | None = None) -> FastAPI:
    """Build a fully composed FastAPI application.

    Passing ``settings`` makes the factory deterministic for tests and
    embedding; otherwise the process-wide cached settings are used.
    """

    app_settings = settings if settings is not None else get_app_settings()
    api_prefix = normalize_api_prefix(app_settings.API_PREFIX)

    if is_core_enabled("logging"):
        setup_logging(app_settings)

    app = FastAPI(
        lifespan=lifespan,
        docs_url=join_path(api_prefix, "docs"),
        redoc_url=join_path(api_prefix, "redoc"),
        openapi_url=join_path(api_prefix, "openapi.json"),
        swagger_ui_oauth2_redirect_url=join_path(api_prefix, "docs/oauth2-redirect"),
    )

    # Runtime state is initialized explicitly here; consumers never need to
    # guess whether an attribute exists.
    app.state.settings = app_settings
    app.state.api_prefix = api_prefix
    app.state.service_registrations = []
    app.state.runtime_services = []
    app.state.startup_complete = False
    app.state.shutdown_complete = False

    configure_middleware(app, app_settings)
    install_unified_exception_handlers(app)
    configure_routing(app, app_settings)
    return app
