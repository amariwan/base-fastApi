# Service Boundaries

This document explains the hexagonal architecture used inside `src/app/services/` and how a service becomes part of the running application. The full normative guide is [src/app/services/README.md](../../src/app/services/README.md); this page is the architectural summary and the registration contract.

## Hexagonal architecture in practice

```mermaid
flowchart TB
    subgraph INBOUND[Inbound adapters]
        HTTP[HTTP router<br/>api/]
        WS[WebSocket / event consumer<br/>when needed]
    end

    subgraph HEX[Service hexagon]
        direction TB
        UC[Application use cases<br/>application/use_cases]
        PORT_IN[Inbound input contracts<br/>DTOs]
        PORT_OUT[Outbound ports<br/>Protocol / ABC]
        DOMAIN[Domain<br/>entities · value objects · invariants]
    end

    subgraph OUTBOUND[Outbound adapters]
        REPO[SQLAlchemy repository]
        STORE[Storage client]
        AIADP[Core AI adapter]
        CLIENT[External HTTP client]
    end

    subgraph EXTERNAL[External systems]
        DB[(Database)]
        OBJ[(Object storage)]
        LLM[Model provider]
        THIRD[Third-party API]
    end

    HTTP --> PORT_IN --> UC
    WS --> UC
    UC --> DOMAIN
    UC --> PORT_OUT
    REPO -. implements .-> PORT_OUT
    STORE -. implements .-> PORT_OUT
    AIADP -. implements .-> PORT_OUT
    CLIENT -. implements .-> PORT_OUT
    REPO --> DB
    STORE --> OBJ
    AIADP --> LLM
    CLIENT --> THIRD
```

**The rule:** the hexagon does not import the adapters. The composition root chooses them. A use case can run with a SQLAlchemy repository, an in-memory fake, or an HTTP client without changing a line of business logic.

### Allowed dependencies

| Layer | May import |
| --- | --- |
| Domain | Standard library and framework-independent domain contracts |
| Application | Its own Domain and ports, plus approved shared contracts |
| Infrastructure | Its own Domain, Application ports, Core infrastructure |
| API | Its own Application, API schemas, approved Core HTTP/Auth dependencies |
| Bootstrap | Whatever is needed to assemble the service |

### Forbidden dependencies

```text
domain         -> api | application | infrastructure | FastAPI | SQLAlchemy
application    -> api | infrastructure | concrete core_db implementations | HTTP schemas
service_a      -> service_b.infrastructure | service_b.internal_domain | service_b.private_use_cases
```

Additional rules:

- Domain entities are not ORM models.
- Use cases do not receive FastAPI `Request` objects and do not raise `HTTPException`.
- ORM models are not exposed as public API contracts.
- Commits belong to one owner, usually the application use case, not a repository.

## Where a service sits in the repository

```text
src/app/services/<service_name>/
├── integration.py      # discovery entrypoint: register_service()
├── api/                # inbound HTTP adapters
├── application/        # use cases, DTOs, ports
├── domain/             # framework-independent business model
├── infrastructure/     # outbound adapters
├── contracts/          # optional public service contracts
└── tests/              # service-owned tests
```

This is a reference structure, not a file-generation template. A service with no persistence needs no repository. A service with no HTTP endpoint needs no API layer. Create a layer when it has a responsibility.

## Service discovery and registration

The loader in `src/app/core/core_extensions/loader.py` discovers services by convention:

1. Scan `src/app/services/` for directories that are not prefixed with `_`.
2. Keep only directories containing `integration.py`.
3. Sort module names for deterministic order.
4. Import each module and call `register_service()`.
5. Accept either a `ServiceRegistration` object or a supported mapping.
6. Validate routers, hooks, runtime-config callables, and `use_api_prefix`.
7. Mount routers under the API prefix, guarding against duplicate paths and operation IDs.

```mermaid
flowchart TD
    START[Application starts] --> TOGGLE{extensions enabled?}
    TOGGLE -- no --> NONE[No services registered]
    TOGGLE -- yes --> SCAN[Scan services/ for integration.py]
    SCAN --> EMPTY{modules found?}
    EMPTY -- no --> NONE
    EMPTY -- yes --> IMPORT[Import modules in sorted order]
    IMPORT --> CALL[Call register_service]
    CALL --> VALID{valid registration?}
    VALID -- no --> WARN[Log warning and skip module]
    WARN --> ANY{any valid left?}
    VALID -- yes --> KEEP[Collect ServiceRegistration]
    KEEP --> ANY
    ANY -- no --> FAIL[RuntimeError: no valid registrations]
    ANY -- yes --> ROUTERS[Register routers with duplicate guard]
    ROUTERS --> LIFESPAN[Lifespan runs startup hooks]
    LIFESPAN --> RUNTIME[RuntimeService recorded]
    RUNTIME --> HEALTH["/health service diagnostics"]
    RUNTIME --> SHUTDOWN[Shutdown hooks in reverse order]
```

Important behavior:

- No discovered modules is not an error: the application starts with no services.
- A discovered but broken service is a configuration bug. If modules exist but none produce a valid registration, startup fails with a `RuntimeError`.
- A registration without routers is rejected by `get_service_registrations()`.
- Import or registration failures are logged and skipped, but silent partial composition is not the goal; fix the service.

### The registration contract

```python
from collections.abc import Mapping

from fastapi import APIRouter

from app.core.core_extensions import ServiceRegistration

router = APIRouter(prefix="/orders", tags=["orders"])


async def open_order_cache(app: object) -> object:
    return {"cache": "handle"}


def close_order_cache(app: object, startup_result: object) -> None:
    ...


def runtime_config() -> Mapping[str, object]:
    return {"orders": {"max_batch_size": 100}}


def register_service() -> ServiceRegistration:
    return ServiceRegistration(
        name="orders",
        routers=[router],
        startup_hooks=[open_order_cache],
        shutdown_hooks=[close_order_cache],
        runtime_config_hook=runtime_config,
        use_api_prefix=True,
    )
```

| Field | Meaning |
| --- | --- |
| `name` | Stable service identifier used in logs, health, and runtime config |
| `routers` | FastAPI routers to mount; required by the loader |
| `startup_hooks` | Callables receiving the app; may be sync or async |
| `shutdown_hooks` | Callables receiving the app and the matching startup result |
| `runtime_config_hook` | Callable returning a mapping of redacted diagnostics |
| `use_api_prefix` | Mount under `API_PREFIX` (default) or at the root |

Hooks are paired by index: the result of `startup_hooks[i]` is passed to `shutdown_hooks[i]`. Shutdown runs in reverse service order and reverse hook order. A service whose startup fails is rolled back immediately, and previously started services are rolled back too.

Background tasks returned by a startup hook are not awaited; they are retained as startup results so the shutdown hook can cancel or await them.

## Cross-service communication

Allowed:

- Public contracts inside the same modular backend.
- Consumer-defined ports implemented by the other service's public adapter.
- HTTP/RPC between independently deployed services.
- Integration events for asynchronous communication.

Forbidden:

- Importing another service's private repository, ORM models, or internal use cases.
- Writing directly to another service's tables.
- Circular service dependencies.

## Extraction readiness

A service directory does not make a microservice. The platform keeps extraction possible by enforcing boundaries, but deployment stays a single process unless you explicitly build a standalone entrypoint, independent configuration, health endpoints, data ownership, and a migration strategy for that service.
