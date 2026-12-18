"""Backward-compatible import surface for the application.

New code should import from :mod:`app.main` or :mod:`app.bootstrap`.
"""

from app.bootstrap.factory import create_app
from app.bootstrap.lifespan import lifespan
from app.bootstrap.routing import join_path, register_core_routers
from app.main import app

__all__ = ["app", "create_app", "join_path", "lifespan", "register_core_routers"]
