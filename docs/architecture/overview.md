# Architecture Overview

`base-fastApi` is a modular monolith. One ASGI application hosts many feature-owned business modules, all sharing a technical platform. The architecture is organized around three questions:

1. **What is the runtime flow?** A client request crosses middleware, routing, authentication, and a business adapter.
2. **What is the dependency direction?** Business rules point inward; infrastructure points toward them.
3. **Where does shared capability live?** In `app.core`, never inside a feature service.

The package is `app`, rooted at `src/app/`.

```text
src/app/
├── asgi.py       # ASGI entrypoint: from app.main import app
├── main.py       # app = create_app()
├── bootstrap/    # composition root: factory, middleware, routing, lifespan
├── config.py     # validated environment settings
├── core/         # technical platform
├── shared/       # stable cross-service contracts and utilities
└── services/     # business capabilities
```

`views.py` remains as a backward-compatible import surface listing `app`, `create_app`, `lifespan`, `join_path`, and `register_core_routers`.

## System architecture

The diagram separates what runs at request time from what merely depends on what.

```mermaid
flowchart TB
    CLIENT[HTTP and WebSocket clients]

    subgraph PROCESS[Application process]
        direction TB
        ASGI[ASGI app<br/>asgi.py -> main.py]
        BOOT[Composition root<br/>bootstrap/factory.py]

        subgraph MW[Middleware stack]
            direction LR
            M1[Request ID]
            M2[CORS]
            M3[HTTP logging]
            M4[Security headers]
            M5[Request size]
            M6[Rate limit]
            M7[Message language]
        end

        subgraph SERVICE[Feature-owned service]
            direction TB
            API[API adapter<br/>routers and schemas]
            APP[Application<br/>use cases and ports]
            DOMAIN[Domain<br/>entities and invariants]
            ADAPTER[Infrastructure adapters<br/>repositories and clients]
        end

        subgraph CORE[Shared Core platform]
            direction LR
            AUTH[core_auth]
            DB[core_db]
            STORAGE[core_storage]
            CACHE[core_cache]
            CHANNELS[core_channels]
            EMAIL[core_email]
            LOG[core_logging]
            MSGS[core_messages]
            AI[core_ai<br/>optional]
            EXT[core_extensions]
        end

        BOOT --> MW --> API
        API --> APP --> DOMAIN
        ADAPTER -. implements ports .-> APP
        CORE --> ADAPTER
        CORE --> API
    end

    PG[(PostgreSQL, MySQL or SQLite)]
    S3[(S3-compatible storage)]
    REDIS[(Redis, optional)]
    PROVIDERS[AI providers, optional]

    CLIENT --> ASGI
    ADAPTER --> PG
    ADAPTER --> S3
    CORE --> REDIS
    ADAPTER --> PROVIDERS
```

**How to read it**

- Solid arrows are runtime calls.
- The dotted arrow from `Infrastructure adapters` to `Application` is dependency inversion: the adapter implements a port that the use case defined.
- Core modules are used by API and Infrastructure adapters. Core does not import feature services.
- Domain never points outward. It has no FastAPI, SQLAlchemy, or Core dependency.
- Optional external systems are drawn separately because they are exactly that: optional.

## Request lifecycle

The middleware order is fixed in `src/app/bootstrap/middleware.py`. Because Starlette wraps the application in registration order, the first entry in `EXECUTION_ORDER` runs first:

```text
request_id -> cors -> http_logging -> security_headers -> request_size -> rate_limit -> message_language
```

Each layer can be disabled through settings or Core toggles. When enabled, a rejection (for example `413` from the size limit or `429` from rate limiting) short-circuits before the router.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant ASGI as ASGI app
    participant MW as Middleware stack
    participant DEP as Auth dependencies
    participant R as Router handler
    participant UC as Application use case
    participant DM as Domain
    participant AD as Infra adapter

    C->>ASGI: HTTP request
    ASGI->>MW: enter outermost layer
    MW->>MW: assign or validate X-Request-ID
    MW->>MW: CORS, logging, headers, size, rate limit, language
    alt request rejected by middleware
        MW-->>C: 413 or 429 with request ID
    else request accepted
        MW->>DEP: route dependency resolution
        DEP->>DEP: extract Bearer token
        DEP->>DEP: validate JWT, normalize claims, expand roles
        alt missing or invalid identity
            DEP-->>C: 401 unified error envelope
        else authenticated
            DEP->>DEP: RBAC and ACL checks
            alt insufficient permission
                DEP-->>C: 403 with required roles
            else authorized
                DEP->>R: UserClaims injected
                R->>UC: validated input DTO
                UC->>DM: business invariant
                UC->>AD: port call
                AD-->>UC: adapted result
                UC-->>R: application output
                R-->>MW: response schema
                MW-->>C: HTTP response with X-Request-ID
            end
        end
    end
```

Not every endpoint uses every participant. Public routes skip the auth dependencies; routes without persistence skip the adapter. The diagram shows where ownership changes hands, not a mandatory call chain for every handler.

### Error handling in the lifecycle

- `RequestValidationError` is translated by the global validation handler into a `400` unified envelope (`VALIDATION_FAILED`).
- `UnifiedApiError` is translated into its registered HTTP status and error code.
- Unexpected exceptions propagate to the server; the HTTP logging middleware records faults with the request ID when fault logging is enabled.
- Auth dependencies return `401` for identity failures and `403` for authorization failures with structured details.

See [Security](../reference/security.md) for the token and permission model.

## Dependency direction

The architecture follows the dependency rule from the [service guide](../../src/app/services/README.md):

```mermaid
flowchart LR
    subgraph INBOUND[Inbound]
        HTTP[HTTP request]
        ROUTER[API adapter]
    end
    subgraph BUSINESS[Business]
        USE[Application use case]
        PORT[Port / Protocol]
        ENTITY[Domain entity]
    end
    subgraph OUTBOUND[Outbound]
        ADP[Infrastructure adapter]
        SYS[External system]
    end

    HTTP --> ROUTER --> USE
    USE --> ENTITY
    USE --> PORT
    ADP -. implements .-> PORT
    ADP --> SYS
```

Imports point left, toward business rules. The composition root binds the concrete adapter to the port; the use case never knows which adapter it received.

## Application composition

`create_app()` in `src/app/bootstrap/factory.py` performs five steps in order:

1. Resolve settings (injected settings win, otherwise cached process settings).
2. Configure logging when the logging Core is enabled.
3. Construct `FastAPI` with docs, Redoc, OpenAPI, and OAuth redirect URLs derived from the normalized API prefix.
4. Initialize explicit runtime state (`settings`, `api_prefix`, `service_registrations`, `runtime_services`, `startup_complete`, `shutdown_complete`).
5. Configure middleware, install unified exception handlers, and compose routing (including duplicate-route detection).

Passing a settings object makes the factory deterministic for tests and embedding. Importing the application creates the FastAPI instance but does not open network connections.

## Health endpoints

`core_api.healthcheck` registers three routes, at the root and again under a non-empty API prefix:

| Route | Purpose | Contents |
| --- | --- | --- |
| `GET /health` | Readiness | App state, database, storage, arq, and per-service diagnostics |
| `GET /health/ready` | Readiness alias | Same as `/health` |
| `GET /health/live` | Liveness | App state only |

Readiness returns `503` when any check reports `fail`. Database and storage checks report `skipped` when those capabilities are disabled. Storage is enabled by default with the S3 backend, so a local run without S3 settings reports storage as `fail` rather than `skipped`; set `STORAGE_BACKEND=filesystem` for a green local readiness check. Service checks summarize startup hook results and redacted runtime configuration.

## Where to go next

- [Service boundaries](service-boundaries.md) for the hexagonal model and registration contract.
- [Lifecycle](lifecycle.md) for startup and shutdown behavior.
- [Decisions](decisions.md) for the reasoning behind these choices.
