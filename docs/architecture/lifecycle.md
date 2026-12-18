# Application Lifecycle

The application lifecycle is owned by `src/app/bootstrap/lifespan.py`. Imports create no engines, pools, or background tasks; resources are opened when the ASGI server enters the lifespan and closed when it exits.

## Startup

```mermaid
flowchart TD
    A[ASGI server starts] --> B[create_app: settings, middleware, routes]
    B --> C[Enter lifespan]
    C --> D[Open AsyncExitStack]
    D --> E{Database enabled?}
    E -- yes --> F[Register database cleanup first<br/>so it runs last]
    E -- no --> G[Register cache, channels, email cleanup]
    F --> G
    G --> H{Database enabled?}
    H -- yes --> I[Startup checks<br/>storage probe · DB probe · migration policy]
    H -- no --> J[Log: database disabled]
    I --> K{Extensions enabled?}
    J --> K
    K -- yes --> L[Run service startup hooks in registration order]
    K -- no --> M[No runtime services]
    L --> N[Record RuntimeService results]
    M --> N
    N --> O[Register service cleanup]
    O --> P[Set startup_complete = true]
    P --> Q[Serve requests]
```

### Startup checks

When the database is enabled, `perform_startup_checks()`:

1. Probes storage (when the storage Core is enabled) and logs the result.
2. Probes the database and logs the result.
3. Chooses a migration mode:
   - `RUN_MIGRATIONS_ON_STARTUP=true` (the code default) forces `always`.
   - Otherwise `MIGRATIONS_ON_STARTUP_MODE` is `auto`, `always`, or `never`.
4. In `auto` mode, inspects Alembic heads versus the database revision, runs `upgrade` when needed, and otherwise optionally creates missing tables when `DB_AUTO_CREATE_TABLES=true`.
5. Coordinates migrations with a PostgreSQL advisory lock (`MIGRATIONS_ADVISORY_LOCK_USE`), automatically skipped where the engine does not support it.

`STARTUP_FAIL_ON_ERROR` decides whether database-probe or migration failures abort startup. It defaults to `false`, which means the application can start in a degraded state and report the problem through logs and readiness checks. Set it to `true` when a deployment must never serve without a healthy database or applied migrations. Storage probe failures are logged but do not abort startup.

### Service startup

Services are started only when the extensions Core is enabled and at least one registration exists. Startup hooks run in registration order. If one fails:

1. That service's own shutdown hooks run immediately.
2. Previously started services are shut down in reverse order.
3. The exception propagates and the application fails to start.

This avoids a half-initialized process. Hook results are stored in `RuntimeService.startup_results` and exposed through health diagnostics.

## Shutdown

```mermaid
flowchart TD
    A[Server stops or lifespan exits] --> B{Exception during startup or serving?}
    B -- yes --> C[Close resource stack]
    B -- no --> C
    C --> D[AsyncExitStack unwinds in reverse registration order]
    D --> E[Service shutdown hooks<br/>reverse service and hook order]
    E --> F[Email dispatcher]
    F --> G[Channel layer]
    G --> H[Cache backend]
    H --> I[Database engine]
    I --> J[Set startup_complete = false<br/>shutdown_complete = true]
    J --> K[Process exits]
```

Cleanup order is the reverse of startup because the database is registered first and must be disposed last, after services and Core providers that may still use it.

### Cleanup guarantees

- Each cleanup runs under `asyncio.timeout(SHUTDOWN_TIMEOUT_SECONDS)`, default 10 seconds.
- A timeout is logged as an error; cleanup continues with the next resource.
- An ordinary cleanup exception is logged with a traceback and does not prevent remaining cleanups.
- `CancelledError` is logged and re-raised, because cancellation must propagate.
- `close_resource_stack()` shields the close task so a cancellation of the request does not silently abandon cleanup; if the outer wait is cancelled, it still waits for or cancels the inner task within the timeout.
- Database disposal only happens if the session manager was actually initialized, and the cached manager is cleared afterwards.

Cleanup is best-effort by design: a broken provider must not hang process exit forever, and a timeout is reported rather than hidden.

## Runtime state

`create_app()` initializes these attributes explicitly, so consumers never guess whether they exist:

| Attribute | Meaning |
| --- | --- |
| `app.state.settings` | Resolved `AppSettings` |
| `app.state.api_prefix` | Normalized API prefix |
| `app.state.service_registrations` | Registrations discovered at routing time |
| `app.state.runtime_services` | Services started by the lifespan |
| `app.state.startup_complete` | True while serving |
| `app.state.shutdown_complete` | True after the lifespan exits |

## Design consequences

- **Predictable tests.** `create_app(settings)` is deterministic, and resources require an actual lifespan context (`with TestClient(app)`) rather than a bare import.
- **Fail-fast option.** Teams that require strict startup can set `STARTUP_FAIL_ON_ERROR=true`; teams that prefer availability keep the default degraded-start behavior.
- **No import-time I/O.** Tooling, workers, and tests can import modules safely.
- **Bounded shutdown.** A stuck provider cannot block termination indefinitely, but the timeout is visible in logs rather than silently ignored.

## Relevant settings

| Setting | Default | Effect |
| --- | --- | --- |
| `SHUTDOWN_TIMEOUT_SECONDS` | `10.0` | Per-resource cleanup bound |
| `STARTUP_FAIL_ON_ERROR` | `false` | Abort startup on probe/migration failure |
| `DB_PROBE_TIMEOUT_SECONDS` | `5` | Database probe timeout |
| `S3_PROBE_TIMEOUT_SECONDS` | `5` | Storage probe timeout |
| `MIGRATION_TIMEOUT_SECONDS` | `300` | Migration execution bound |
| `RUN_MIGRATIONS_ON_STARTUP` | `true` | Force migration mode `always` when DB is enabled |
| `MIGRATIONS_ON_STARTUP_MODE` | `auto` | Migration policy when the flag above is false |
| `DB_AUTO_CREATE_TABLES` | `true` | Create metadata tables when no migration is needed |

See [Configuration](../guides/configuration.md) for the complete surface.
