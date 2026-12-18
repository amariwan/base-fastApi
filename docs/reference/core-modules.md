# Core Module Reference

`src/app/core/` is the technical platform. It contains framework integrations and reusable infrastructure, never business rules for a feature service. Core modules may depend on each other where a contract requires it, but Core never imports a feature service.

Every module has its own README next to the code; this page is the map.

## Module map

| Module | Responsibility | Enabled by default | Detailed docs |
| --- | --- | --- | --- |
| `bootstrap` (in `src/app/bootstrap`) | Composition root: factory, middleware order, routing, lifespan | n/a | [Lifecycle](../architecture/lifecycle.md) |
| `core_api` | Health, readiness, liveness, whoami, runtime config, diagnostic schemas | Yes | [Overview](../architecture/overview.md#health-endpoints) |
| `core_auth` | JWT validation, claim normalization, RBAC guards, ACL engine | Yes | [core_auth README](../../src/app/core/core_auth/README.md), [Security](security.md) |
| `core_ai` | Optional providers, inference, retrieval, agents, MCP, workflows, evaluations | No | [core_ai README](../../src/app/core/core_ai/README.md), [AI](ai.md) |
| `core_cache` | Async JSON cache; in-memory default, Redis optional | Yes | [core_cache README](../../src/app/core/core_cache/README.md) |
| `core_channels` | Optional WebSocket Pub/Sub; memory or Redis | No | [core_channels README](../../src/app/core/core_channels/README.md) |
| `core_db` | SQLAlchemy metadata, URL construction, async sessions, migration helpers | No | [core_db README](../../src/app/core/core_db/README.md) |
| `core_email` | Message construction, console/SMTP delivery, optional Celery enqueue | Yes | [core_email README](../../src/app/core/core_email/README.md) |
| `core_extensions` | Service discovery, registration validation, startup/shutdown hooks | Yes | [Service boundaries](../architecture/service-boundaries.md) |
| `core_logging` | Stdlib-compatible logger adapters, JSON formatter, journey diagnostics | Yes | [core_logging README](../../src/app/core/core_logging/README.md) |
| `core_messages` | Message catalogs and request-language resolution | Yes | `core_messages/loader.py` (no module README) |
| `core_middleware` | Request ID, HTTP logging, size limits, security headers, rate limiting, profiling | Yes | [Request lifecycle](../architecture/overview.md#request-lifecycle) |
| `core_storage` | Provider-independent storage contract; filesystem and S3 adapters | Yes | [core_storage README](../../src/app/core/core_storage/README.md) |
| `core_users` | Optional local email-first identity, scrypt hashing, user lifecycle | Yes | [core_users README](../../src/app/core/core_users/README.md) |
| `startup_checks.py` | Storage/DB probes and migration orchestration | n/a | [Lifecycle](../architecture/lifecycle.md) |

"Enabled by default" reflects `core_toggles.is_core_enabled()` when no environment override is set. `core_users` being enabled means the module may be used; it does not create users or tables by itself.

## Key public surfaces

Import stable symbols from a package's `__init__.py`, not from implementation modules:

```python
from app.core.core_extensions import ServiceRegistration
from app.core.core_storage import StorageClient, StorageDep
from app.core.core_ai import AIRequest, Capability, get_ai_client
from app.core.core_auth import CurrentUser, require_read, require_write
from app.core.core_messages import msg, MessageKeys
```

Concrete providers, settings internals, and compatibility shims are not the preferred application API. Verify a symbol exists in the module's `__init__.py` before depending on it.

## Shared contracts (`src/app/shared/`)

| Package | Purpose |
| --- | --- |
| `errors/` | `UnifiedApiError`, error registry, envelope builder, global handlers |
| `exceptions/` | API-level exception types and compatibility handlers |
| `jobs/` | Job-store port, models, exceptions, optional ARQ provider stub |
| `schemas/` | Shared API schemas, including error payloads |
| `utils/` | Pagination, text, time, and UUID helpers |
| `types.py` | `JSONValue` and other stable type aliases |

`shared` is for stable, truly reusable contracts. It is not a place for business logic or hidden coupling between services.

## Design rules

- A Core module owns its expected runtime errors and translates provider failures while preserving the cause.
- Factories stay lazy when a provider SDK is optional.
- Importing a module must not open connections or start background work.
- Settings are validated through the existing Pydantic providers and cached per process.
- A second implementation exists only when a real second backend exists (for example filesystem and S3 storage, memory and Redis cache).
- Do not add `core/utils.py`, a global dependency container, or a `BaseService` without a demonstrated cross-module contract.

## Toggles

Disable any module without deleting code:

```bash
CORE_AI_ENABLED=false
DISABLED_CORES="channels db"
DB_ENABLED=false        # legacy alias still honored
```

Resolution order is documented in [Configuration](../guides/configuration.md#core-toggles).
