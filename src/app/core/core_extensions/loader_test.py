import asyncio
from contextlib import suppress
from typing import Any, cast

import pytest
from app.core.core_extensions.loader import (
    RuntimeService,
    ServiceRegistration,
    _maybe_await,
    run_service_shutdown,
    run_service_startup,
)
from fastapi import FastAPI


def test_maybe_await_returns_task_without_awaiting() -> None:
    async def _run() -> str:
        task: asyncio.Task[str] = asyncio.create_task(asyncio.sleep(0, result="done"))
        try:
            returned = await _maybe_await(task)
            assert returned is task
            return cast(str, await cast(asyncio.Task[str], returned))
        finally:
            if not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

    assert asyncio.run(_run()) == "done"


def test_run_service_shutdown_uses_lifo_hook_order() -> None:
    calls: list[tuple[str, str | None]] = []

    async def hook_one(_: FastAPI, startup_result: Any) -> None:
        calls.append(("hook_one", startup_result))

    async def hook_two(_: FastAPI, startup_result: Any) -> None:
        calls.append(("hook_two", startup_result))

    runtime = RuntimeService(
        registration=ServiceRegistration(
            name="service-test",
            shutdown_hooks=[hook_one, hook_two],
        ),
        startup_results=["startup_one", "startup_two"],
    )

    asyncio.run(run_service_shutdown(FastAPI(), [runtime]))
    assert calls == [
        ("hook_two", "startup_two"),
        ("hook_one", "startup_one"),
    ]


def test_run_service_startup_rolls_back_started_services() -> None:
    calls: list[tuple[str, object]] = []

    async def start_first(_: FastAPI) -> str:
        calls.append(("start", "first"))
        return "first-resource"

    async def stop_first(_: FastAPI, startup_result: object) -> None:
        calls.append(("stop", startup_result))

    async def start_second(_: FastAPI) -> None:
        calls.append(("start", "second"))
        raise RuntimeError("second failed")

    registrations = [
        ServiceRegistration(name="first", startup_hooks=[start_first], shutdown_hooks=[stop_first]),
        ServiceRegistration(name="second", startup_hooks=[start_second]),
    ]

    with pytest.raises(RuntimeError, match="second failed"):
        asyncio.run(run_service_startup(FastAPI(), registrations))

    assert calls == [
        ("start", "first"),
        ("start", "second"),
        ("stop", "first-resource"),
    ]


def test_run_service_startup_rolls_back_partial_hooks_of_failing_service() -> None:
    calls: list[tuple[str, object]] = []

    async def start_ok(_: FastAPI) -> str:
        calls.append(("start", "ok"))
        return "resource"

    async def start_fail(_: FastAPI) -> None:
        raise RuntimeError("hook failed")

    async def stop_ok(_: FastAPI, startup_result: object) -> None:
        calls.append(("stop", startup_result))

    async def stop_never_started(_: FastAPI, startup_result: object) -> None:
        calls.append(("stop-unstarted", startup_result))

    registration = ServiceRegistration(
        name="partial",
        startup_hooks=[start_ok, start_fail],
        shutdown_hooks=[stop_ok, stop_never_started],
    )

    with pytest.raises(RuntimeError, match="hook failed"):
        asyncio.run(run_service_startup(FastAPI(), [registration]))

    assert calls == [
        ("start", "ok"),
        ("stop-unstarted", None),
        ("stop", "resource"),
    ]
