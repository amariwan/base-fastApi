"""HTTP routing composition for the application.

The routing module owns API-prefix normalization, deterministic router
registration and duplicate-route detection. It is intentionally independent
from the application factory so it can be exercised in isolation.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import cast

from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute
from fastapi.utils import generate_unique_id

from app.config import AppSettings
from app.core.core_api.healthcheck import healthcheck_router
from app.core.core_api.runtime_config import runtime_config_router
from app.core.core_api.whoami import whoami_router
from app.core.core_extensions.loader import (
    ServiceRegistration,
    discover_service_module_names,
    get_service_registrations,
    register_service_routers,
)
from app.core.core_toggles import is_core_enabled

logger = logging.getLogger("app_logger")

__all__ = [
    "RouteRegistry",
    "configure_routing",
    "join_path",
    "normalize_api_prefix",
    "register_core_routers",
    "register_extension_routers",
]


def normalize_api_prefix(prefix: str | None) -> str:
    """Return a canonical API prefix (``""`` or ``"/segment/..."``).

    Raises:
        ValueError: If the prefix contains whitespace, a query, a fragment,
            an absolute URL, or path parameters. Prefixes are configuration,
            not untrusted input, so invalid values fail fast.
    """

    raw = (prefix or "").strip()
    if not raw or raw == "/":
        return ""
    if "://" in raw:
        raise ValueError(f"API prefix must be an absolute path, got URL: {prefix!r}")
    if "?" in raw or "#" in raw:
        raise ValueError(f"API prefix must not contain a query or fragment: {prefix!r}")
    if not raw.startswith("/"):
        raw = f"/{raw}"
    raw = re.sub(r"/+", "/", raw).rstrip("/")
    if not raw:
        return ""
    if any(char.isspace() for char in raw):
        raise ValueError(f"API prefix must not contain whitespace: {prefix!r}")
    if "{" in raw or "}" in raw:
        raise ValueError(f"API prefix must not contain path parameters: {prefix!r}")
    return raw


def join_path(prefix: str | None, suffix: str) -> str:
    """Join an API prefix and a route suffix into a normalized absolute path."""

    normalized_prefix = normalize_api_prefix(prefix)
    normalized_suffix = suffix.strip("/")
    if not normalized_prefix:
        return f"/{normalized_suffix}" if normalized_suffix else "/"
    if not normalized_suffix:
        return normalized_prefix
    return f"{normalized_prefix}/{normalized_suffix}"


def _join_route_path(prefix: str, path: str) -> str:
    """Join a router prefix and a route path without dropping trailing slashes."""

    if not prefix:
        return path or "/"
    if not path:
        return prefix
    return f"{prefix.rstrip('/')}/{path.lstrip('/')}"


def _expanded_methods(methods: set[str] | frozenset[str] | None) -> set[str]:
    """Return methods including implicit ``HEAD`` support for ``GET`` routes."""

    expanded = {method.upper() for method in (methods or set())}
    if "GET" in expanded:
        expanded.add("HEAD")
    return expanded


@dataclass
class RouteRegistry:
    """Tracks registered paths and operation IDs for one application."""

    _routes: dict[tuple[str, str], str] = field(default_factory=dict)
    _operation_ids: dict[str, str] = field(default_factory=dict)

    def seed_from_app(self, app: FastAPI) -> None:
        """Reserve routes that FastAPI created itself (docs, OpenAPI, ...)."""

        for route in app.routes:
            path = getattr(route, "path", None)
            methods = getattr(route, "methods", None)
            if not isinstance(path, str) or not methods:
                continue
            self.reserve(path, methods, source="fastapi")

    def reserve(
        self,
        path: str,
        methods: set[str] | frozenset[str] | None,
        *,
        source: str,
        operation_id: str | None = None,
    ) -> None:
        """Reserve a route and optional operation ID, raising on conflicts."""

        for method in sorted(_expanded_methods(methods)):
            key = (path, method)
            existing = self._routes.get(key)
            if existing is not None:
                raise RuntimeError(
                    f"Duplicate route registration: {method} {path} from {source!r} conflicts with {existing!r}"
                )
            self._routes[key] = source

        if operation_id is None:
            return
        existing_operation = self._operation_ids.get(operation_id)
        if existing_operation is not None:
            raise RuntimeError(
                f"Duplicate OpenAPI operationId {operation_id!r} from {source!r} conflicts with {existing_operation!r}"
            )
        self._operation_ids[operation_id] = source


def _iter_route_specs(router: APIRouter, prefix: str = "") -> Iterator[tuple[str, APIRoute]]:
    """Yield ``(full_path, route)`` pairs, following nested router includes."""

    for route in router.routes:
        if isinstance(route, APIRoute):
            yield _join_route_path(prefix, route.path_format or route.path), route
            continue

        nested_router = getattr(route, "original_router", None)
        if isinstance(nested_router, APIRouter):
            include_context = getattr(route, "include_context", None)
            nested_prefix = getattr(include_context, "prefix", "") if include_context is not None else ""
            yield from _iter_route_specs(nested_router, _join_route_path(prefix, nested_prefix))
            continue

        if isinstance(route, APIRouter):
            yield from _iter_route_specs(route, prefix)


def _route_operation_id(path_format: str, route: APIRoute) -> str | None:
    if route.operation_id:
        return route.operation_id
    if not route.methods:
        return None
    route_view = cast(
        APIRoute,
        SimpleNamespace(name=route.name, path_format=path_format, methods=route.methods),
    )
    return generate_unique_id(route_view)


def _include_router(
    app: FastAPI,
    registry: RouteRegistry,
    router: APIRouter,
    *,
    prefix: str,
    source: str,
) -> None:
    for path, route in _iter_route_specs(router, prefix):
        registry.reserve(
            path,
            route.methods,
            source=source,
            operation_id=_route_operation_id(path, route),
        )
    if prefix:
        app.include_router(router, prefix=prefix)
    else:
        app.include_router(router)


def register_core_routers(
    app: FastAPI,
    api_prefix: str,
    registry: RouteRegistry | None = None,
) -> None:
    """Register core routers at the root and under the API prefix.

    A non-empty prefix is required for the second registration; otherwise the
    same routes would be included twice at the same path.
    """

    route_registry = registry if registry is not None else RouteRegistry()
    core_routers = (healthcheck_router, whoami_router, runtime_config_router)
    for router in core_routers:
        _include_router(app, route_registry, router, prefix="", source=f"core:{router.prefix or 'root'}")
        if api_prefix:
            _include_router(app, route_registry, router, prefix=api_prefix, source=f"core:{api_prefix}")


def _resolve_service_registrations() -> list[ServiceRegistration]:
    """Load service registrations, distinguishing "none" from "broken"."""

    if not is_core_enabled("extensions"):
        return []

    module_names = discover_service_module_names()
    if not module_names:
        logger.info("No service integration modules discovered")
        return []
    # Errors from a discovered but broken service are configuration bugs and
    # must fail fast instead of silently starting a half-composed application.
    return get_service_registrations()


def register_extension_routers(
    app: FastAPI,
    api_prefix: str,
    registrations: list[ServiceRegistration],
    registry: RouteRegistry | None = None,
) -> None:
    """Register extension routers through the shared duplicate guard."""

    route_registry = registry if registry is not None else RouteRegistry()

    def _register(router: APIRouter, prefix: str, registration: ServiceRegistration) -> None:
        _include_router(
            app,
            route_registry,
            router,
            prefix=prefix,
            source=f"service:{registration.name}",
        )

    register_service_routers(app, api_prefix, registrations, registrar=_register)


def configure_routing(app: FastAPI, settings: AppSettings) -> None:
    """Compose all HTTP routes for ``app`` deterministically."""

    api_prefix = normalize_api_prefix(settings.API_PREFIX)
    registry = RouteRegistry()
    registry.seed_from_app(app)

    if is_core_enabled("api"):
        register_core_routers(app, api_prefix, registry)

    service_registrations = _resolve_service_registrations()
    register_extension_routers(app, api_prefix, service_registrations, registry)

    app.state.api_prefix = api_prefix
    app.state.service_registrations = service_registrations
