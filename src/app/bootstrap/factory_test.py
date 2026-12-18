"""Tests for application factory composition and isolation."""

from __future__ import annotations

import pytest

from app.bootstrap.factory import create_app
from app.config import AppSettings, get_app_settings


class TestFactoryComposition:
    def test_state_is_initialized_explicitly(self) -> None:
        app = create_app(AppSettings(API_PREFIX="/api"))

        assert app.state.settings.API_PREFIX == "/api"
        assert app.state.api_prefix == "/api"
        assert app.state.service_registrations == []
        assert app.state.runtime_services == []
        assert app.state.startup_complete is False
        assert app.state.shutdown_complete is False

    def test_docs_paths_share_the_normalized_prefix(self) -> None:
        app = create_app(AppSettings(API_PREFIX="custom/"))

        assert app.docs_url == "/custom/docs"
        assert app.redoc_url == "/custom/redoc"
        assert app.openapi_url == "/custom/openapi.json"
        assert app.swagger_ui_oauth2_redirect_url == "/custom/docs/oauth2-redirect"

    def test_factory_does_not_mutate_cached_settings(self) -> None:
        before = get_app_settings().API_PREFIX

        create_app(AppSettings(API_PREFIX="//temporary//"))

        assert get_app_settings().API_PREFIX == before

    def test_factory_rejects_invalid_api_prefix(self) -> None:
        with pytest.raises(ValueError, match="API prefix"):
            create_app(AppSettings(API_PREFIX="https://example.com/api"))

    def test_factory_returns_isolated_apps(self) -> None:
        first = create_app()
        second = create_app()

        assert first is not second
        assert first.state is not second.state
        assert first.state.service_registrations is not second.state.service_registrations
        assert first.state.runtime_services is not second.state.runtime_services
        assert len(first.user_middleware) == len(second.user_middleware)


class TestFactoryToggles:
    def test_disabled_core_modules_are_not_composed(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DISABLED_CORES", "api,middleware,messages")
        app = create_app(AppSettings(CORS_ALLOWED_ORIGINS=""))

        assert app.user_middleware == []
        paths = app.openapi()["paths"]
        assert "/health" not in paths

    def test_disabled_extensions_produce_empty_registration_state(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("EXTENSIONS_ENABLED", "false")

        app = create_app()

        assert app.state.service_registrations == []


class TestEntrypoints:
    def test_main_asgi_and_views_share_one_app(self) -> None:
        from app.asgi import app as asgi_app
        from app.main import app as main_app
        from app.views import app as views_app

        assert main_app is asgi_app
        assert main_app is views_app
