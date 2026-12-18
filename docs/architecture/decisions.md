# Architectural Decisions and Trade-offs

This page records the reasoning behind the shape of the repository. It is not a formal ADR log, but each decision states context, choice, and consequence.

## 1. Modular monolith first

**Context.** Distributed systems add network partitions, eventual consistency, deployment coordination, and observability overhead. Most business backends do not need that on day one, but many teams regret an unstructured monolith later.

**Decision.** Ship one FastAPI application with many feature-owned modules, explicit boundaries, and a documented structure that could be extracted later.

**Why.** A modular monolith keeps transactions simple, local development fast, and refactoring cheap while preserving the option to extract a service. Boundaries are enforced by imports and review, not by the network.

**Consequence.** A service directory is *not* an independently deployable microservice. Extraction requires a standalone entrypoint, independent configuration, health endpoints, data ownership, and migration responsibilities. The platform supports that path; it does not automate it.

## 2. Hexagonal and clean architecture where it pays

**Context.** Framework-coupled business logic is hard to test and expensive to migrate. Uniform layering everywhere creates ceremony for simple features.

**Decision.** Apply dependency inversion inside services, with Domain and Application independent of FastAPI, SQLAlchemy, and provider SDKs. Use the minimum structure a service actually needs.

**Why.** The expensive dependencies are the ones that change: databases, providers, transports. Isolating them makes the business rules testable with plain fakes.

**Consequence.** More files for a large service, fewer for a small one. The [service guide](../../src/app/services/README.md) explicitly allows a single `use_cases.py` when that is enough.

### A real example: the storage boundary

`core_storage` demonstrates the pattern already used by the platform:

```python
# The contract (app/core/core_storage/base.py)
class StorageClient(ABC):
    @abstractmethod
    def upload_file(self, file_bytes: bytes, path: str, *, content_type: str = ...) -> FileMetadata: ...


# Two interchangeable implementations
class FilesystemStorageClient(StorageClient): ...


class S3StorageClient(StorageClient): ...


# The composition root (app/core/core_storage/factory.py)
@functools.cache
def get_storage_client() -> StorageClient:
    settings = get_storage_settings()
    if settings.STORAGE_BACKEND == StorageBackend.S3:
        from app.core.core_storage.s3 import S3StorageClient

        return S3StorageClient(settings)
    return FilesystemStorageClient(settings)
```

Callers import `StorageClient` or the FastAPI `StorageDep`, never `boto3` or a provider type. Swapping filesystem for S3 is a configuration change. Tests can use the filesystem adapter without S3 credentials.

## 3. Core platform separate from feature services

**Context.** Authentication, database sessions, storage, middleware, and logging are needed by many services. Copying them into each service creates inconsistent security and duplicated bugs.

**Decision.** Put reusable technical capability in `src/app/core/`. Feature services depend on Core; Core never imports feature services.

**Why.** One place to fix a JWT validation bug or a connection-pool leak. Business rules stay in the service that owns them, which keeps Core generic.

**Consequence.** Core must remain genuinely reusable. A service-specific rule does not belong there. Core modules have their own READMEs and tests.

## 4. Optional infrastructure by default

**Context.** Many templates require PostgreSQL, Redis, and a cloud account before the first request works. That raises onboarding cost and makes tests brittle.

**Decision.** External capabilities are disabled or default to local implementations: database disabled, AI disabled, channels disabled, cache in memory, email console. The application starts without credentials.

**Why.** A developer can run the code, read it, and execute tests immediately. Production integrations are explicit decisions rather than hidden prerequisites.

**Consequence.** "Starts without infrastructure" is not the same as "works without infrastructure." Endpoints that need identity still need an IdP or a dev token; persistence still needs a database. Distinguish runtime services from installed Python packages: `redis` and `celery` are optional *extras* in `pyproject.toml`, while database drivers, `boto3`, and Pydantic AI providers are installed dependencies that stay dormant until configured.

## 5. Lifecycle ownership in the lifespan

**Context.** Import-time engines and global connections break tests, workers, and CLI tools. Unbounded shutdown can hang a deployment.

**Decision.** Open resources in the FastAPI lifespan, record runtime state on `app.state`, and close in reverse order with a per-resource timeout.

**Why.** Ownership is explicit and testable. Failure during startup rolls back what was already started. Shutdown cannot hang forever.

**Consequence.** Some setup requires a running lifespan context (`with TestClient(app)`), not a bare import. This is a feature: it prevents accidental I/O in tests.

## 6. Security architecture

**Implemented by the platform:**

- JWT parsing and validation with JWKS or HMAC modes.
- Rejection of `alg=none`; HMAC algorithms removed from the allowed list in JWKS mode.
- Configurable issuer, audience, expiry, and clock-skew validation.
- Normalized `UserClaims` with deduplicated roles and groups.
- Role extraction from Keycloak-style claims, optional prefix stripping, and hierarchy expansion.
- Declarative RBAC guards (`require_read`, `require_write`, `require_delete`, `require_admin`, `require_any`).
- Per-resource ACLs with Unix-style owner/group/other semantics.
- Request size limits, security headers, request IDs, CORS, and an optional in-process rate limiter.
- Redacted runtime configuration and secret-safe AI telemetry.

**Left to deployment and product configuration:**

- Choosing a real identity provider and protecting its keys.
- TLS termination and HSTS/CSP policy.
- Setting `AUTH_VALIDATE_SIGNATURE=true` in production (the code default for `AppSettings` is `false`, while `AuthSettings` defaults to `true`; verify your effective configuration).
- Role names, tenant claim mapping, and authorization policy for each business resource.
- Database credentials, network isolation, backups, and secret management.
- Rate limiting at the edge; the built-in limiter is in-process and per-worker.
- Auditing, data retention, and privacy requirements.

The platform provides primitives, not a compliance certification. See [Security](../reference/security.md).

## 7. Explicit configuration instead of a global container

**Context.** Service locators and global DI containers hide dependencies and complicate testing.

**Decision.** Use Pydantic settings with cached providers and FastAPI dependencies. Wire services through their own bootstrap modules and the registration hook.

**Why.** Dependencies are visible in signatures. Tests can inject settings into `create_app()` and override FastAPI dependencies.

**Consequence.** More explicit wiring for large systems. That is the intended trade: clarity over magic.

## Comparison

| Dimension | Minimal FastAPI starter | base-fastApi | Fully custom platform |
| --- | --- | --- | --- |
| Initial complexity | One app file | Layered app with Core modules | Organization-specific |
| Shared infrastructure | None | Auth, DB, storage, cache, channels, email, middleware, logging, health | Whatever exists internally |
| Modularity | Ad hoc | Documented boundaries, registration contract | Custom governance |
| Configuration overhead | Minimal | Explicit settings and toggles | Bespoke config system |
| Flexibility | High but unstructured | High inside a known structure | Highest, at highest cost |
| Time to first endpoint | Minutes | Longer setup, faster second service | Months |
| Operational responsibility | Yours | Yours, with primitives | Yours plus platform maintenance |
| Long-term maintenance | Grows with each service | Centralized platform fixes | Requires a platform team |

No benchmark or adoption statistic is claimed here. The difference is structural: base-fastApi front-loads infrastructure that a starter leaves to you, while a custom platform can be tailored further at the cost of building and maintaining it.

## When should you use base-fastApi?

**Good fit**

- You expect multiple business capabilities in one backend.
- You need consistent auth, lifecycle, error handling, and health behavior.
- You want a documented structure that humans and coding agents can follow.
- You value local-first development and tests without external services.
- You may extract services later but do not want distributed complexity now.

**Poor fit**

- A single prototype endpoint or a throwaway script.
- A team that needs a radically different architecture or runtime.
- An organization with an existing platform that this would duplicate.
- A project that requires a specific compliance certification out of the box.

## Known limitations

- `services/` is empty by default; the platform is a foundation, not a product.
- The built-in rate limiter is per-process, not a distributed edge control.
- Core AI has no persistent vector database adapter, durable conversation store, scheduler, or public inference API.
- Modular services are not automatically independently deployable.
- The Docker and CI files contain environment-specific assumptions; verify them for your target before relying on them. See [Deployment](../guides/deployment.md).
- Documentation can lag behind code. When it does, the code wins and the discrepancy should be fixed.
