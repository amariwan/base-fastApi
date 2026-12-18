# base-fastApi

**Build business APIs. Keep the backend platform out of your way.**

A modular FastAPI foundation for teams that need more than a demo scaffold: explicit service boundaries, reusable authentication and authorization, lifecycle-owned infrastructure, optional AI access, and a serious quality toolchain — without forcing a database, Redis, or cloud provider on day one.

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-F5C518.svg)](LICENSE)

> Start as a modular monolith. Preserve the boundaries that let services evolve independently later.

---

## What is base-fastApi?

`base-fastApi` is a backend template and technical platform for Python services built on FastAPI. The repository itself is the product: a working application shell plus a curated set of Core modules that cover the concerns almost every business API reinvents.

The Python package is named `app`. Business capabilities live in `src/app/services/`, shared platform code in `src/app/core/`, and stable cross-service contracts in `src/app/shared/`. The application is composed in `src/app/bootstrap/` and exposed through `src/app/asgi.py`.

It is aimed at backend engineers and small platform teams who want a sensible default architecture, not a framework that hides product decisions.

## Why this exists

Most FastAPI starters help you create an endpoint. The expensive work starts afterwards:

- validating JWTs and normalizing identity claims;
- mapping roles, groups, and per-resource permissions;
- loading validated configuration without import-time side effects;
- owning database engines, sessions, transactions, and migrations;
- providing one storage contract for filesystem and object storage;
- installing middleware in a predictable order;
- registering feature routers and their startup/shutdown hooks;
- exposing health, readiness, and redacted runtime diagnostics;
- keeping AI provider access bounded, private, and optional;
- keeping lint, typing, and tests fast enough to trust.

Each of these is small in isolation and expensive in aggregate. `base-fastApi` implements them once, behind explicit contracts, so a new business service starts with infrastructure instead of a blank page.

## Problems it solves

| Recurring problem | Platform response |
| --- | --- |
| Authentication is added later and inconsistently | JWKS or HMAC JWT validation, normalized `UserClaims`, RBAC guards, role hierarchy, per-resource ACLs |
| Infrastructure is created at import time | Lazy providers and lifespan-owned startup/shutdown |
| Every service invents its own configuration | Validated Pydantic settings with explicit defaults and feature toggles |
| Routers and lifecycle hooks are wired by hand | Deterministic service discovery through `services/<name>/integration.py` |
| Storage code leaks SDK types into business code | One `StorageClient` contract with filesystem and S3 implementations |
| Health checks are happy-path only | Liveness, readiness, dependency probes, and service startup diagnostics |
| AI calls are scattered through business logic | Optional, policy-controlled Core AI behind service-owned ports |
| Errors differ per endpoint | Unified API error envelope and validation handling |
| Tests need a database, Redis, and a model server | External infrastructure is disabled by default |

## Key capabilities

**Platform layer (`src/app/core/`)**

- **Authentication and authorization** — JWKS or HMAC JWT validation, Keycloak-style role extraction, role hierarchy, FastAPI role guards, and Linux-style per-resource ACLs.
- **Persistence** — async SQLAlchemy sessions, explicit transaction ownership, PostgreSQL/MySQL/SQLite URL construction, Alembic migrations, and a configurable startup migration policy.
- **Storage** — one application-facing contract with filesystem and S3-compatible implementations, path normalization, and lazy provider creation.
- **Cache and realtime** — in-process cache by default, optional Redis cache, and optional in-process or Redis WebSocket channels.
- **Email** — console or SMTP delivery with optional Celery enqueueing and direct-delivery fallback.
- **HTTP safety** — request IDs, structured logging, request/upload limits, security headers, in-process rate limiting, CORS, and a unified error envelope.
- **Operations** — `/health`, `/health/ready`, `/health/live`, startup probes, migration coordination, redacted runtime configuration, and bounded resource cleanup.
- **Local identity** — optional email-first user model with scrypt password hashing.
- **Service discovery** — cohesive capabilities register routers and lifecycle hooks through a single integration module.

**AI infrastructure (`src/app/core/core_ai/`)**

Core AI is optional and disabled by default. It provides internal building blocks for local and cloud model providers, typed output, streaming, embeddings, retrieval, agents, tool permissions, MCP clients, workflows, and evaluations. Cloud transmission, cloud fallback, prompt storage, and response storage are opt-in. It exposes Python APIs, not a public AI endpoint.

[Explore the Core AI architecture →](src/app/core/core_ai/README.md)

## Architecture at a glance

```mermaid
flowchart LR
    CLIENT[HTTP / WebSocket clients]

    subgraph APP[Application process]
        direction TB
        ASGI[ASGI entrypoint<br/>asgi.py]
        BOOT[Bootstrap / composition root<br/>factory · middleware · routing · lifespan]
        subgraph SVC[Feature-owned service]
            API[API adapter<br/>routers · schemas]
            UC[Application<br/>use cases · ports]
            DOM[Domain<br/>entities · invariants]
            INFRA[Infrastructure<br/>repositories · clients]
        end
        CORE[Core platform<br/>auth · db · storage · cache · email · logging · ai]
    end

    EXT_DB[(Database)]
    EXT_S3[(Object storage)]
    EXT_REDIS[(Redis<br/>optional)]
    EXT_AI[AI providers<br/>optional]

    CLIENT --> ASGI --> BOOT --> API
    API --> UC --> DOM
    INFRA -. implements ports .-> UC
    CORE --> INFRA
    CORE --> API
    INFRA --> EXT_DB
    INFRA --> EXT_S3
    CORE --> EXT_REDIS
    INFRA -->|via Core AI| EXT_AI
```

Solid arrows show runtime request flow; dotted arrows show dependency inversion. Business code depends on its own ports, never on concrete infrastructure. Core provides reusable technical capabilities to adapters and API layers, and never imports a feature service.

The full diagram set lives in the [architecture documentation](docs/architecture/overview.md).

## Design principles

1. **Modular monolith first.** One deployable application, many business modules with explicit boundaries. A service directory is not automatically a microservice; extraction stays possible without being mandatory.
2. **Dependency inversion where it pays.** Domain and Application code stay independent of FastAPI, SQLAlchemy, provider SDKs, and concrete Core implementations.
3. **Composition over magic.** Application wiring is explicit in `src/app/bootstrap/`; service registration is declarative and observable.
4. **Optional infrastructure.** No database, Redis, object storage, or AI provider is required to understand or test the codebase.
5. **Explicit lifecycle ownership.** Startup, failure handling, and shutdown are owned by the lifespan and bounded by timeouts.
6. **Minimum viable architecture.** No generic `BaseService`, global DI container, or speculative abstraction without a demonstrated contract.

[Read the architectural decisions →](docs/architecture/decisions.md)

## Request and service flow

A request crosses transport, middleware, authentication, routing, and business layers in a fixed order. Service registration is the other half of the story: feature modules are discovered from the filesystem and contribute routers and lifecycle hooks to the same application.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant M as Middleware stack
    participant R as Router / API adapter
    participant A as Application use case
    participant D as Domain
    participant I as Infrastructure adapter
    participant X as External system

    C->>M: HTTP request
    M->>M: request ID, CORS, logging, headers, size, rate limit
    M->>R: forwarded request
    R->>R: authenticate and authorize
    R->>A: validated input
    A->>D: business operation
    A->>I: port call
    I->>X: database / storage / provider
    X-->>I: result
    I-->>A: mapped result
    A-->>R: application output
    R-->>M: HTTP response
    M-->>C: response with X-Request-ID
```

The sequence diagram is illustrative of the intended layering; a given endpoint only includes the participants it actually uses. Rejections from middleware (for example `413`, `429`) short-circuit before the router.

[Walk through the full request lifecycle →](docs/architecture/overview.md#request-lifecycle)

## Modular service architecture

A business capability becomes a module under `src/app/services/<name>/` with an `integration.py` entrypoint:

```python
# src/app/services/notes/api/router.py
from fastapi import APIRouter

router = APIRouter(prefix="/notes", tags=["notes"])


@router.get("")
async def list_notes() -> list[str]:
    return []


# src/app/services/notes/integration.py
from app.core.core_extensions import ServiceRegistration

from .api.router import router


def register_service() -> ServiceRegistration:
    return ServiceRegistration(
        name="notes",
        routers=[router],
        # startup_hooks=[...], shutdown_hooks=[...], runtime_config_hook=...
    )
```

The loader discovers integration modules, validates registrations, mounts routers under the API prefix (unless `use_api_prefix=False`), and runs startup/shutdown hooks in a deterministic order. Import or registration failures are logged and skipped; if no valid registration remains, startup fails instead of running a half-composed application.

```mermaid
flowchart TD
    FS[services/&lt;name&gt;/integration.py] --> DISC[discover_service_module_names]
    DISC --> LOAD[load_service_registrations]
    LOAD --> REG[ServiceRegistration]
    REG --> ROUTES[register_service_routers]
    REG --> START[run_service_startup]
    START --> RT[RuntimeService]
    RT --> HEALTH[health diagnostics]
    RT --> STOP[run_service_shutdown]
```

Start the application and call `GET /api/notes`; readiness also reports a `service.notes` entry. This example is deliberately one layer. The [service guide](src/app/services/README.md) and the [step-by-step walkthrough](docs/guides/create-service.md) add domain invariants, application ports, infrastructure adapters, and tests.

## Application lifecycle

Importing the application performs no I/O. Resources are opened by the FastAPI lifespan and closed in reverse order.

| Phase | Behavior |
| --- | --- |
| Composition | `create_app()` resolves settings, configures logging, middleware, and routes, and initializes explicit `app.state` fields. |
| Startup | Cleanup handlers are registered first. When the database is enabled, storage/database probes and the migration policy run. Feature-service startup hooks then run in registration order. |
| Serving | `app.state.startup_complete` is true. Health diagnostics expose service startup results and redacted runtime configuration. |
| Shutdown | Services, email, channels, cache, and the database close under a per-resource timeout. Failures are logged; cancellation propagates. |

A startup-hook failure shuts down the services already started and aborts startup. Probe or migration failures abort startup only with `STARTUP_FAIL_ON_ERROR=true`; otherwise the application starts in a degraded state and readiness reports the failure.

[Lifecycle details →](docs/architecture/lifecycle.md)

## Configuration philosophy

Every major platform capability is independently configurable. With `STORAGE_BACKEND=filesystem`, local defaults require no network services; production integrations remain explicit.

| Capability | Default | Optional path |
| --- | --- | --- |
| Database | Disabled | PostgreSQL, MySQL, or SQLite |
| Cache | In-process memory | Redis (`uv sync --extra redis`) |
| WebSocket channels | Disabled | In-process or Redis Pub/Sub |
| Storage | S3 backend setting; use `filesystem` locally | S3-compatible object storage |
| Email | Console | SMTP and optional Celery |
| AI | Disabled | Local Ollama, compatible endpoint, or allowlisted cloud provider |
| Rate limiting | Disabled | In-process fixed window |

Defaults come from code, not from `.env.example`. Copy the example file when you want a fully commented starting point, then review every value before starting.

[Configuration reference →](docs/guides/configuration.md) · [`.env.example`](.env.example)

## Quick start

**Requirements:** Python 3.12+, [`uv`](https://docs.astral.sh/uv/), and optionally [`just`](https://just.systems/).

```bash
git clone https://github.com/amariwan/base-fastApi.git
cd base-fastApi
uv sync --group dev
just dev
```

Or without `just`:

```bash
uv run -m fastapi dev src/app/asgi.py --port 5000
```

The application starts without a database, Redis, or AI credentials. Readiness may still report storage as `fail` until a backend is configured: set `STORAGE_BACKEND=filesystem` and a writable `FILESYSTEM_ROOT` for a fully green local check.

- OpenAPI UI: `http://localhost:5000/api/docs` (default `API_PREFIX=/api`)
- Liveness: `http://localhost:5000/health/live`
- Readiness: `http://localhost:5000/health/ready`
- Root health: `http://localhost:5000/health`

Health routes are also mounted under the API prefix. If you start from `.env.example`, `API_PREFIX=/api/v1`, so the docs URL becomes `http://localhost:5000/api/v1/docs`.

For a configured environment:

```bash
cp .env.example .env
# Review the values first; the example contains placeholders, not production defaults.
just dev
```

[Full quickstart →](docs/guides/quickstart.md)

## Quality workflow

```bash
just test-unit          # tests marked unit
just test-integration   # tests marked integration
just test-e2e           # tests marked e2e
just lint               # Ruff lint + format check
just mypy               # static typing
just pyright            # independent type analysis
just test-cov           # coverage report with a 75% gate
just check              # lint + mypy + pyright + all test markers
```

Tests use pytest markers (`unit`, `integration`, `e2e`); discovery is configured in `pytest.ini` and marker assignment for `tests/` lives in `tests/conftest.py`. Co-located tests under `src/app/` are outside that default discovery and are run explicitly with `just test src/app`. External AI/model integrations stay opt-in, so normal test runs need neither credentials nor a model server.

[Testing guide →](docs/guides/quickstart.md#testing) · [CI pipeline](.github/workflows/ci.yml)

## When should you use base-fastApi?

| Concern | Minimal FastAPI starter | base-fastApi | Fully custom platform |
| --- | --- | --- | --- |
| Initial complexity | Very low | Moderate | High |
| Shared infrastructure | None | Auth, DB, storage, cache, email, middleware, health, logging | Whatever exists internally |
| Modularity | Ad hoc | Documented service boundaries and registration contract | Whatever the team builds |
| Configuration overhead | Minimal | Explicit settings and toggles | Fully bespoke |
| Flexibility | High, but you build everything | High inside a known structure | Highest |
| Operational responsibility | Yours | Yours, with sensible primitives | Yours, plus platform maintenance |
| Long-term maintenance | Grows with each new service | Centralized platform changes | Internal platform team required |

**Use it when** you are building more than one service, expect the backend to live for years, need consistent auth/lifecycle/error behavior, or want a documented structure that humans and coding agents can follow.

**Choose something smaller when** you are prototyping a single endpoint, building a throwaway script, or need an architecture fundamentally different from FastAPI plus layered business services.

**Choose a fully custom platform when** you have dedicated platform engineers, unusual compliance or runtime requirements, or existing internal infrastructure that should not be replaced.

[Detailed comparison and trade-offs →](docs/architecture/decisions.md#comparison)

## Deployment and operations

| Concern | What the repository provides |
| --- | --- |
| Runtime | `just dev`, `just dev-uvicorn`, and `just prod` (Gunicorn + Uvicorn workers) |
| Container | Multi-stage `Dockerfile` exposing port 5000; verify its base image for your target |
| Probes | `/health/live` and `/health/ready`, also mounted under `API_PREFIX` |
| Migrations | Alembic through `just migrate`, `just db-up`, `just db-check`, `just db-validate` |
| Inspection | `GET {API_PREFIX}/runtime-config` (admin role; secrets redacted) |
| Configuration | Environment variables or `.env`; never bake secrets into images |

The Dockerfile is a starting point, not a verified artifact for every environment; the deployment guide documents its current base-image assumptions. TLS, secret management, backups, edge rate limiting, and observability exporters remain deployment responsibilities.

[Deployment guide →](docs/guides/deployment.md)

## Honest boundaries

This repository is a foundation, not a finished product. It deliberately does not invent your domain model, tenant rules, persistence schema, API versioning policy, or deployment topology. Core AI does not claim a persistent vector database, durable conversation store, or public inference API. Those belong to concrete product requirements and service-owned adapters.

The repository ships with empty `services/` by default: you add business capabilities. Existing module documentation is the source of truth for each Core capability, and the code is the source of truth for everything else.

## Documentation

| Start here | |
| --- | --- |
| [Documentation index](docs/README.md) | Everything below, organized by intent |
| [Architecture overview](docs/architecture/overview.md) | System shape, request lifecycle, diagrams |
| [Service boundaries](docs/architecture/service-boundaries.md) | Hexagonal architecture and discovery |
| [Lifecycle](docs/architecture/lifecycle.md) | Startup, failure handling, shutdown |
| [Decisions and trade-offs](docs/architecture/decisions.md) | Why the platform looks like this |
| [Configuration](docs/guides/configuration.md) | Settings, toggles, environment |
| [Creating a service](docs/guides/create-service.md) | End-to-end service example |
| [Deployment](docs/guides/deployment.md) | Docker, CI, operations |
| [Core modules](docs/reference/core-modules.md) | Module-by-module reference |
| [Security](docs/reference/security.md) | Auth, RBAC, ACL, deployment responsibilities |
| [AI](docs/reference/ai.md) | Core AI capabilities and safety model |

## Contributing

Issues and pull requests are welcome. Before proposing a new abstraction, check whether a focused service implementation or an existing Core contract already solves the problem.

1. Fork the repository.
2. Create a focused branch.
3. Add behavior-focused tests.
4. Run the relevant quality checks.
5. Open a pull request that explains the contract and compatibility impact.

## License

Released under the [MIT License](LICENSE).
