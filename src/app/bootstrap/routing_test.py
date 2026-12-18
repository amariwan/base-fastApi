"""Tests for routing composition, prefix normalization and duplicate guards."""

from __future__ import annotations

import pytest
from fastapi import APIRouter, FastAPI

from app.bootstrap.routing import (
    RouteRegistry,
    configure_routing,
    join_path,
    normalize_api_prefix,
    register_extension_routers,
)
from app.config import AppSettings
from app.core.core_extensions.loader import ServiceRegistration


def _router(path: str, *, name: str, operation_id: str | None = None) -> APIRouter:
    router = APIRouter()

    @router.get(path, name=name, operation_id=operation_id)
    async def endpoint() -> dict[str, bool]:
        return {"ok": True}

    return router


class TestNormalizeApiPrefix:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, ""),
            ("", ""),
            ("/", ""),
            ("api", "/api"),
            ("/api", "/api"),
            ("/api/", "/api"),
            ("//api//v1//", "/api/v1"),
            ("  /api/v1  ", "/api/v1"),
        ],
    )
    def test_normalizes_valid_prefixes(self, raw: str | None, expected: str) -> None:
        assert normalize_api_prefix(raw) == expected

    @pytest.mark.parametrize(
        "raw",
        ["https://example.com/api", "/api?version=1", "/api#fragment", "/api/{tenant}", "/api v1"],
    )
    def test_rejects_invalid_prefixes(self, raw: str) -> None:
        with pytest.raises(ValueError, match="API prefix"):
            normalize_api_prefix(raw)


class TestJoinPath:
    def test_joins_with_empty_prefix(self) -> None:
        assert join_path("", "docs") == "/docs"

    def test_joins_with_prefix(self) -> None:
        assert join_path("/api", "/openapi.json") == "/api/openapi.json"

    def test_normalizes_both_sides(self) -> None:
        assert join_path("api/", "docs/oauth2-redirect/") == "/api/docs/oauth2-redirect"


class TestDuplicatePrevention:
    def test_duplicate_route_is_rejected(self) -> None:
        app = FastAPI()
        registry = RouteRegistry()
        registrations = [
            ServiceRegistration(name="one", routers=[_router("/duplicate", name="one")]),
            ServiceRegistration(name="two", routers=[_router("/duplicate", name="two")]),
        ]

        with pytest.raises(RuntimeError, match="Duplicate route registration"):
            register_extension_routers(app, "/api", registrations, registry)

    def test_duplicate_operation_id_is_rejected(self) -> None:
        app = FastAPI()
        registry = RouteRegistry()
        registrations = [
            ServiceRegistration(name="one", routers=[_router("/a", name="a", operation_id="shared")]),
            ServiceRegistration(name="two", routers=[_router("/b", name="b", operation_id="shared")]),
        ]

        with pytest.raises(RuntimeError, match="Duplicate OpenAPI operationId"):
            register_extension_routers(app, "/api", registrations, registry)

    def test_get_and_head_routes_conflict(self) -> None:
        registry = RouteRegistry()
        registry.reserve("/resource", {"GET"}, source="get")

        with pytest.raises(RuntimeError, match="Duplicate route registration"):
            registry.reserve("/resource", {"HEAD"}, source="head")

    def test_registry_seeds_existing_app_routes(self) -> None:
        app = FastAPI()
        registry = RouteRegistry()
        registry.seed_from_app(app)

        with pytest.raises(RuntimeError, match="Duplicate route registration"):
            registry.reserve("/openapi.json", {"GET"}, source="service")


class TestConfigureRouting:
    def test_empty_prefix_registers_core_routers_once(self) -> None:
        app = FastAPI()
        app.state.api_prefix = ""
        app.state.service_registrations = []

        configure_routing(app, AppSettings(API_PREFIX=""))

        assert app.state.api_prefix == ""
        paths = app.openapi()["paths"]
        assert "/health" in paths
        assert "/api/health" not in paths

    def test_openapi_schema_has_unique_operation_ids(self) -> None:
        from app.bootstrap.factory import create_app

        schema = create_app(AppSettings()).openapi()
        operation_ids = [
            operation["operationId"]
            for path_item in schema["paths"].values()
            for operation in path_item.values()
            if isinstance(operation, dict) and "operationId" in operation
        ]

        assert operation_ids
        assert len(operation_ids) == len(set(operation_ids))

    def test_prefix_is_stored_normalized(self) -> None:
        app = FastAPI()
        app.state.api_prefix = ""
        app.state.service_registrations = []

        configure_routing(app, AppSettings(API_PREFIX="/custom/"))

        assert app.state.api_prefix == "/custom"

    def test_broken_discovered_service_fails_fast(self, monkeypatch: pytest.MonkeyPatch) -> None:
        app = FastAPI()
        app.state.api_prefix = ""
        app.state.service_registrations = []
        monkeypatch.setattr(
            "app.bootstrap.routing.discover_service_module_names",
            lambda: ["app.services.broken.integration"],
        )

        def _raise() -> list[ServiceRegistration]:
            raise RuntimeError("broken service")

        monkeypatch.setattr("app.bootstrap.routing.get_service_registrations", _raise)

        with pytest.raises(RuntimeError, match="broken service"):
            configure_routing(app, AppSettings())

    def test_disabled_extensions_skip_service_discovery(self, monkeypatch: pytest.MonkeyPatch) -> None:
        app = FastAPI()
        app.state.api_prefix = ""
        app.state.service_registrations = []
        monkeypatch.setenv("EXTENSIONS_ENABLED", "false")

        def _unexpected() -> list[str]:
            raise AssertionError("service discovery must not run")

        monkeypatch.setattr("app.bootstrap.routing.discover_service_module_names", _unexpected)

        configure_routing(app, AppSettings())

        assert app.state.service_registrations == []
