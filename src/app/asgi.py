"""Expose the FastAPI app instance for ASGI servers."""

from app.main import app

__all__ = ["app"]
