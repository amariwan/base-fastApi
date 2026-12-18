"""Tests for lifespan startup, rollback, shutdown and cancellation."""

from __future__ import annotations

import asyncio
import importlib
import logging
import time
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from app.bootstrap.factory import create_app
from app.bootstrap.lifespan import close_resource_stack

lifespan_module = importlib.import_module("app.bootstrap.lifespan")


def _async_recorder(calls: list[str], name: str, *, fail: bool = False) -> Callable[[], Awaitable[None]]:
    async def _record() -> None:
        calls.append(name)
        if fail:
            raise RuntimeError(f"{name} failed")

    return _record


class TestLifespanLifecycle:
    def test_successful_startup_and_shutdown(self) -> None:
        app = create_app()

        with TestClient(app) as client:
            assert app.state.startup_complete is True
            assert app.state.shutdown_complete is False
            response = client.get("/health/live")
            assert response.status_code == 200, response.json()

        assert app.state.startup_complete is False
        assert app.state.shutdown_complete is True

    def test_failed_startup_unwinds_partially_initialized_resources(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: list[str] = []
        app = create_app()

        async def _fail_startup(*_args: object, **_kwargs: object) -> None:
            calls.append("startup-checks")
            raise RuntimeError("startup failed")

        monkeypatch.setenv("DB_ENABLED", "true")
        monkeypatch.setattr(lifespan_module, "get_db_settings", lambda: SimpleNamespace(DB_ENABLED=True))
        monkeypatch.setattr(lifespan_module, "perform_startup_checks", _fail_startup)
        monkeypatch.setattr(lifespan_module, "_close_database", _async_recorder(calls, "database"))
        monkeypatch.setattr(lifespan_module, "close_cache", _async_recorder(calls, "cache"))
        monkeypatch.setattr(lifespan_module, "close_channel_layer", _async_recorder(calls, "channels"))
        monkeypatch.setattr(lifespan_module, "close_email_dispatcher", _async_recorder(calls, "email"))

        with pytest.raises(RuntimeError, match="startup failed"), TestClient(app):
            pass

        assert calls == ["startup-checks", "email", "cache", "database"]
        assert app.state.shutdown_complete is True

    def test_failed_service_startup_still_unwinds_core_resources(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: list[str] = []
        app = create_app()

        async def _fail_services(*_args: object, **_kwargs: object) -> None:
            calls.append("services")
            raise RuntimeError("service startup failed")

        monkeypatch.setattr(lifespan_module, "run_service_startup", _fail_services)
        monkeypatch.setattr(lifespan_module, "close_cache", _async_recorder(calls, "cache"))
        monkeypatch.setattr(lifespan_module, "close_email_dispatcher", _async_recorder(calls, "email"))

        with pytest.raises(RuntimeError, match="service startup failed"), TestClient(app):
            pass

        assert calls == ["services", "email", "cache"]

    def test_cleanup_failure_does_not_stop_remaining_cleanups(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: list[str] = []
        app = create_app()
        monkeypatch.setattr(lifespan_module, "close_cache", _async_recorder(calls, "cache", fail=True))
        monkeypatch.setattr(lifespan_module, "close_email_dispatcher", _async_recorder(calls, "email"))

        with TestClient(app) as client:
            assert client.get("/health/live").status_code == 200

        assert calls == ["email", "cache"]

    def test_disabled_extensions_skip_service_startup(self, monkeypatch: pytest.MonkeyPatch) -> None:
        app = create_app()
        monkeypatch.setenv("EXTENSIONS_ENABLED", "false")

        async def _unexpected(*_args: object, **_kwargs: object) -> None:
            raise AssertionError("service startup must not run")

        monkeypatch.setattr(lifespan_module, "run_service_startup", _unexpected)

        with TestClient(app) as client:
            assert client.get("/health/live").status_code == 200


class TestCloseResourceStack:
    def test_cleanup_completes_before_cancellation_is_re_raised(self) -> None:
        async def scenario() -> list[str]:
            cleaned: list[str] = []
            started = asyncio.Event()
            release = asyncio.Event()

            async def _cleanup() -> None:
                started.set()
                await release.wait()
                cleaned.append("done")

            stack = AsyncExitStack()
            await stack.__aenter__()
            stack.push_async_callback(_cleanup)

            task = asyncio.create_task(close_resource_stack(stack, shutdown_timeout=1))
            await started.wait()
            task.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await task
            return cleaned

        assert asyncio.run(scenario()) == ["done"]

    def test_shutdown_timeout_is_bounded(self, caplog: pytest.LogCaptureFixture) -> None:
        async def scenario() -> float:
            started = asyncio.Event()

            async def _hang() -> None:
                started.set()
                await asyncio.sleep(30)

            stack = AsyncExitStack()
            await stack.__aenter__()
            stack.push_async_callback(_hang)
            begin = time.monotonic()
            await close_resource_stack(stack, shutdown_timeout=0.05)
            return time.monotonic() - begin

        with caplog.at_level(logging.ERROR):
            elapsed = asyncio.run(scenario())

        assert elapsed < 2
        assert "timed out" in caplog.text
