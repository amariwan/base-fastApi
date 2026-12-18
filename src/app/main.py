"""ASGI application entrypoint."""

from app.bootstrap.factory import create_app

app = create_app()

__all__ = ["app"]
