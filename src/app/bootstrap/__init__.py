"""Application bootstrap and composition root."""

from __future__ import annotations

from .factory import create_app
from .lifespan import lifespan
from .middleware import EXECUTION_ORDER, MiddlewareLayer, configure_middleware
from .routing import (
    RouteRegistry,
    configure_routing,
    join_path,
    normalize_api_prefix,
    register_core_routers,
    register_extension_routers,
)

__all__ = [
    "EXECUTION_ORDER",
    "MiddlewareLayer",
    "RouteRegistry",
    "configure_middleware",
    "configure_routing",
    "create_app",
    "join_path",
    "lifespan",
    "normalize_api_prefix",
    "register_core_routers",
    "register_extension_routers",
]
