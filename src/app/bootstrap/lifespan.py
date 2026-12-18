"""Application lifespan and deterministic resource cleanup."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from typing import cast

from fastapi import FastAPI

from app.config import AppSettings, get_db_settings
from app.core.core_cache import close_cache
from app.core.core_channels import close_channel_layer
from app.core.core_db.async_db_session_maker import get_sessionmanager
from app.core.core_email import close_email_dispatcher
from app.core.core_extensions.loader import (
    RuntimeService,
    ServiceRegistration,
    run_service_shutdown,
    run_service_startup,
)
from app.core.core_toggles import is_core_enabled
from app.core.startup_checks import perform_startup_checks

logger = logging.getLogger("app_logger")

__all__ = ["close_resource_stack", "lifespan"]

Cleanup = Callable[[], Awaitable[None]]

# Registered in startup order. AsyncExitStack unwinds them in reverse order.
CORE_CLEANUP_ORDER: tuple[str, ...] = ("cache", "channels", "email")


def _core_cleanup(name: str) -> Cleanup:
    cleanups: dict[str, Cleanup] = {
        "cache": close_cache,
        "channels": close_channel_layer,
        "email": close_email_dispatcher,
    }
    return cleanups[name]


def _resolve_settings(app: FastAPI) -> AppSettings:
    settings = getattr(app.state, "settings", None)
    if not isinstance(settings, AppSettings):
        raise RuntimeError("Application state is not initialized: app.state.settings is missing")
    return settings


async def _close_database() -> None:
    """Dispose the cached SQLAlchemy engine, if it was initialized."""

    if get_sessionmanager.cache_info().currsize == 0:
        return
    manager = get_sessionmanager()
    try:
        await manager.close()
    finally:
        get_sessionmanager.cache_clear()


def _push_cleanup(stack: AsyncExitStack, name: str, cleanup: Cleanup, *, timeout: float) -> None:
    async def _run_cleanup() -> None:
        try:
            async with asyncio.timeout(timeout):
                await cleanup()
        except TimeoutError:
            logger.error("Cleanup %s timed out after %ss", name, timeout)
        except asyncio.CancelledError:
            logger.warning("Cleanup %s cancelled", name)
            raise
        except Exception:
            logger.exception("Cleanup %s failed", name)

    stack.push_async_callback(_run_cleanup)


def _register_core_cleanup(stack: AsyncExitStack, *, timeout: float) -> None:
    for name in CORE_CLEANUP_ORDER:
        if is_core_enabled(name):
            _push_cleanup(stack, name, _core_cleanup(name), timeout=timeout)


def _register_database_cleanup(stack: AsyncExitStack, *, timeout: float) -> None:
    _push_cleanup(stack, "database", _close_database, timeout=timeout)


def _register_service_cleanup(
    stack: AsyncExitStack,
    app: FastAPI,
    runtime_services: list[RuntimeService],
    *,
    timeout: float,
) -> None:
    if not runtime_services:
        return

    async def _shutdown_services() -> None:
        await run_service_shutdown(app, runtime_services)

    _push_cleanup(stack, "services", _shutdown_services, timeout=timeout)


async def close_resource_stack(stack: AsyncExitStack, *, shutdown_timeout: float) -> None:
    """Close ``stack`` with a bounded timeout and cancellation-safe semantics."""

    close_task = asyncio.create_task(stack.aclose(), name="app-resource-shutdown")
    try:
        await asyncio.wait_for(asyncio.shield(close_task), timeout=shutdown_timeout)
    except TimeoutError:
        logger.error("Application shutdown timed out after %ss", shutdown_timeout)
        close_task.cancel()
        with suppress(BaseException):
            await close_task
    except asyncio.CancelledError:
        logger.warning("Application shutdown cancelled; waiting for cleanup to finish")
        try:
            await asyncio.wait_for(asyncio.shield(close_task), timeout=shutdown_timeout)
        except TimeoutError:
            logger.error("Application shutdown timed out after cancellation (%ss)", shutdown_timeout)
            close_task.cancel()
            with suppress(BaseException):
                await close_task
        except asyncio.CancelledError:
            close_task.cancel()
            with suppress(BaseException):
                await close_task
        raise


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Start resources, yield, and unwind them in reverse order exactly once."""

    settings = _resolve_settings(app)
    shutdown_timeout = settings.SHUTDOWN_TIMEOUT_SECONDS
    db_settings = get_db_settings()
    database_enabled = db_settings.DB_ENABLED and is_core_enabled("db")
    stack = AsyncExitStack()
    await stack.__aenter__()

    app.state.startup_complete = False
    app.state.shutdown_complete = False

    try:
        # Database is registered first so it is disposed last, after services
        # and the core providers that may use it.
        if database_enabled:
            _register_database_cleanup(stack, timeout=shutdown_timeout)

        _register_core_cleanup(stack, timeout=shutdown_timeout)

        if database_enabled:
            await perform_startup_checks(app_settings=settings, db_settings=db_settings)
        else:
            logger.info("Database disabled - skipping DB init")

        if is_core_enabled("extensions"):
            service_registrations = cast(list[ServiceRegistration], app.state.service_registrations)
            runtime_services = await run_service_startup(app, service_registrations)
        else:
            runtime_services = []
        app.state.runtime_services = runtime_services
        _register_service_cleanup(stack, app, runtime_services, timeout=shutdown_timeout)

        app.state.startup_complete = True
        yield
    except BaseException:
        await close_resource_stack(stack, shutdown_timeout=shutdown_timeout)
        raise
    else:
        await close_resource_stack(stack, shutdown_timeout=shutdown_timeout)
    finally:
        app.state.startup_complete = False
        app.state.shutdown_complete = True
