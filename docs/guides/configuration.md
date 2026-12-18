# Configuration

The application uses Pydantic settings. Every value has a code default; a `.env` file is optional. Values are case-insensitive and unknown keys are ignored.

## Sources and precedence

For each settings class, the effective value comes from (highest priority first):

1. Explicit constructor arguments (used by tests, for example `create_app(settings)`).
2. Process environment variables.
3. `.env` and `.env.dev` files.
4. Field defaults in code.

`AppSettings`, `DbSettings`, `StorageSettings`, `CacheSettings`, `ChannelSettings`, and `EmailSettings` read `(".env", ".env.dev")`. `AuthSettings` reads `AUTH_`-prefixed keys and `RoleSettings` reads `ROLE_`-prefixed keys, with their own env-file resolution (`AUTH_ENV_FILE(S)`, `ROLE_ENV_FILE(S)`, then `APP_ENV_FILE`/`ENV_FILE`, defaulting to `.env`). `AISettings` uses the `AI_` prefix.

Settings are cached per process (`get_app_settings()`, `get_db_settings()`, and the module-specific getters). Tests that change environment variables must call the matching reload helper (for example `reload_auth_settings()`).

> **Code defaults and `.env.example` are not the same.** The example file is a documented template with placeholders. Always confirm effective values before deploying.

## Application settings (`AppSettings`)

| Setting | Default | Purpose |
| --- | --- | --- |
| `API_PREFIX` | `/api` | Prefix for API routes, docs, and OpenAPI; normalized to an absolute path |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `TEST_MODE` | `false` | Test-oriented runtime behavior |
| `PROFILING_ENABLED` | `false` | Enables the profiling middleware |
| `MAX_REQUEST_SIZE_BYTES` | `10485760` | Non-upload request limit |
| `MAX_UPLOAD_SIZE_BYTES` | `52428800` | Multipart upload limit |
| `SHUTDOWN_TIMEOUT_SECONDS` | `10.0` | Per-resource cleanup bound |
| `STARTUP_FAIL_ON_ERROR` | `false` | Abort startup on probe/migration failure |
| `RUN_MIGRATIONS_ON_STARTUP` | `true` | Force migration mode `always` when the DB is enabled |
| `MIGRATIONS_ON_STARTUP_MODE` | `auto` | `auto`, `always`, or `never` when the flag above is false |
| `DB_PROBE_TIMEOUT_SECONDS` | `5` | Database probe timeout |
| `S3_PROBE_TIMEOUT_SECONDS` | `5` | Storage probe timeout |
| `MIGRATION_TIMEOUT_SECONDS` | `300` | Migration bound |
| `MIGRATIONS_ADVISORY_LOCK_USE` | `true` | Coordinate migrations across workers (PostgreSQL) |
| `RATE_LIMIT_ENABLED` | `false` | In-process fixed-window limiter |
| `RATE_LIMIT_MAX_REQUESTS` | `100` | Requests per window |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Window length |
| `CORS_ALLOWED_ORIGINS` | localhost/127.0.0.1 ports 3000 and 3300 | Comma-separated origins |
| `CORS_ALLOW_CREDENTIALS` | `true` | Credentials allowed |
| `CORS_ALLOW_METHODS` / `CORS_ALLOW_HEADERS` | `*` | Comma-separated or wildcard |
| `SECURITY_HEADERS_ENABLED` | `true` | `nosniff` and referrer policy |
| `SECURITY_HEADERS_HSTS_ENABLED` | `false` | HSTS (only meaningful behind TLS) |
| `SECURITY_HEADERS_CSP_ENABLED` | `false` | CSP requires directives |
| `HTTP_LOGGING_ENABLED` | `true` | HTTP logging middleware |
| `HTTP_REQUEST_LOGGING_ENABLED` | `false` | Log each inbound request |
| `HTTP_RESPONSE_LOGGING_ENABLED` | `false` | Log each response with duration |
| `HTTP_FAULT_LOGGING_ENABLED` | `true` | Log exceptions with request ID |

## Authentication and roles

| Setting | Default | Purpose |
| --- | --- | --- |
| `AUTH_MODE` | `jwks` | `jwks` or `hs` |
| `AUTH_JWKS_URL` | unset | JWKS endpoint |
| `AUTH_ISSUER` | unset | Expected `iss` |
| `AUTH_AUDIENCE` | unset | Expected `aud` |
| `AUTH_ALGORITHMS` | `RS256` | Comma-separated; HMAC algorithms are removed in JWKS mode |
| `AUTH_VALIDATE_SIGNATURE` | `true` in `AuthSettings` | Always set explicitly; `AppSettings` declares a different default |
| `AUTH_HS_SECRET` | unset | HMAC secret for `AUTH_MODE=hs` |
| `AUTH_CLOCK_SKEW_SECS` | `60` | 0–900 |
| `AUTH_ROLE_PREFIX` / `ROLE_PREFIX` | `""` effectively | Prefix stripped from roles and groups |
| `ROLES_ACTIVE` / `ROLE_ACTIVE` | `true` | Enforce RBAC |
| `ROLES_READ` / `ROLE_READ_ROLES` | empty list | Roles allowed to read |
| `ROLES_WRITE` / `ROLE_WRITE_ROLES` | empty list | Roles allowed to write (admin always allowed) |
| `ROLES_DELETE` / `ROLE_DELETE_ROLES` | empty list | Roles allowed to delete (admin always allowed) |
| `ROLES_ADMIN` / `ROLE_ADMIN_ROLES` | empty list | Admin roles |
| `ROLES_HIERARCHY` / `ROLE_HIERARCHY` | unset | `admin>editor>reader,user` inheritance chain (read by `RoleSettings` as `ROLE_HIERARCHY`; `ROLES_HIERARCHY` is not consumed by the auth checker) |

> **Empty role lists matter.** With no configured required roles, `require_read`/`require_write`/… allow any authenticated user because there is nothing to check against. Configure roles explicitly for real authorization. `require_write` and `require_delete` automatically include admin roles.

Detailed claim, prefix, hierarchy, and ACL behavior is documented in [core_auth's README](../../src/app/core/core_auth/README.md) and summarized in [Security](../reference/security.md).

## Database

| Setting | Default |
| --- | --- |
| `DB_ENABLED` | `false` |
| `DB_BACKEND` | `postgresql` (`postgresql`, `mysql`, `sqlite`) |
| `DB_IP` | `localhost` |
| `DB_PORT` | backend default (5432/3306) or unset |
| `DB_USERNAME` / `DB_PASSWORD` / `DB_DATABASE` | unset |
| `DB_ENGINE_ECHO` | `false` |
| `DB_POOL_SIZE` | `10` |
| `DB_MAX_OVERFLOW` | `20` |
| `DB_POOL_RECYCLE` | `3600` |
| `DB_POOL_PRE_PING` | `true` |
| `DB_AUTO_CREATE_TABLES` | `true` |

When `DB_ENABLED=true`, username, password, and database name are required except for SQLite, which only needs `DB_DATABASE`. Invalid configuration exits at settings resolution. For SQLite, `DB_DATABASE` is the file path.

## Storage

| Setting | Default |
| --- | --- |
| `STORAGE_BACKEND` | `s3` (`s3` or `filesystem`) |
| `S3_BUCKET` | `""` |
| `S3_ENDPOINT` | unset |
| `S3_ACCESS_KEY_ID` (alias `accessKey`) | unset |
| `S3_SECRET_ACCESS_KEY` (alias `secretKey`) | unset |
| `S3_REGION` | unset |
| `S3_SECURE` | `true` |
| `S3_ADDRESSING_STYLE` | `auto` |
| `S3_PREFIX` | `""` |
| `FILESYSTEM_ROOT` | `/data` |

For local development without object storage, set `STORAGE_BACKEND=filesystem` and a writable `FILESYSTEM_ROOT`. Tests do this automatically.

## Cache, channels, and email

| Setting | Default |
| --- | --- |
| `CACHE_BACKEND` | `memory` (`memory` or `redis`) |
| `CACHE_DEFAULT_TTL_SECONDS` | `300` |
| `CACHE_MAX_ENTRIES` | `1024` |
| `CACHE_KEY_PREFIX` | `app` |
| `CACHE_REDIS_URL` | unset; required for Redis |
| `CHANNELS_ENABLED` | `false` |
| `CHANNELS_BACKEND` | `memory` (`memory` or `redis`) |
| `CHANNELS_REDIS_URL` | unset; required for Redis channels |
| `CHANNELS_PREFIX` | `app:channels` |
| `CHANNELS_QUEUE_SIZE` | `100` |
| `EMAIL_BACKEND` | `console` (`console` or `smtp`) |
| `EMAIL_FROM` | `noreply@localhost` |
| `EMAIL_SMTP_HOST` | required for SMTP |
| `EMAIL_SMTP_PORT` | `587` |
| `EMAIL_SMTP_STARTTLS` / `EMAIL_SMTP_SSL` | `true` / `false` |
| `EMAIL_USE_CELERY` | `false`; requires a broker URL |
| `EMAIL_CELERY_TASK_NAME` | `app.core.email.send` |

Redis and Celery are optional Python extras (`uv sync --extra redis`, `--extra celery`). Their clients are imported lazily.

## AI

AI settings are prefixed with `AI_` and documented in [Core AI's README](../../src/app/core/core_ai/README.md). Key defaults:

| Setting | Default |
| --- | --- |
| `AI_ENABLED` | `false` |
| `AI_DEFAULT_PROVIDER` | `ollama` |
| `AI_DEFAULT_MODEL` | unset; required when enabled |
| `AI_ALLOWED_PROVIDERS` | `ollama` |
| `AI_CLOUD_DATA_ALLOWED` | `false` |
| `AI_CLOUD_FALLBACK_ENABLED` | `false` |
| `AI_REQUEST_TIMEOUT_SECONDS` | `60` |
| `AI_MAX_CONCURRENT_REQUESTS` | `4` |
| `AI_MAX_INPUT_CHARS` | `200000` |
| `AI_MAX_OUTPUT_TOKENS` | `4096` |
| `AI_MAX_TOOL_CALLS` | `8` |
| `AI_STORE_PROMPTS` / `AI_STORE_RESPONSES` | `false` |
| `AI_TRACING_ENABLED` | `false` |

## Core toggles

Each Core module can be disabled without removing code. `is_core_enabled(name)` resolves in this order:

1. A name listed in `DISABLED_CORES` (also `CORES_DISABLED`, `DISABLE_CORES`, `DISABLED_CORE_MODULES`) is disabled.
2. `CORE_<NAME>_ENABLED`.
3. `<NAME>_ENABLED`.
4. Legacy module variable (for example `DB_ENABLED`, `AUTH_ENABLED`, `STORAGE_ENABLED`).
5. Built-in default: `db`, `channels`, and `ai` are disabled; the rest are enabled.

Accepted truthy values: `1`, `true`, `yes`, `on`, `enabled`; falsy: `0`, `false`, `no`, `off`, `disabled`.

## Runtime inspection

`GET {API_PREFIX}/runtime-config` (also mounted at the root when the API Core is enabled) returns the effective configuration for app, DB, auth, roles, storage, and registered services. It requires the admin role and redacts known secrets (`AUTH_HS_SECRET`, `DB_PASSWORD`, `HS_SECRET`, S3 credentials) as `***` or `null`.

## Validation behavior

- Invalid `API_PREFIX` values (URLs, query strings, fragments, whitespace, path parameters) fail fast during app creation.
- Missing database credentials exit at settings resolution when the database is enabled.
- SMTP backend without a host, Celery without a broker URL, Redis cache without a URL, and Redis channels without a URL raise validation errors.
- The S3 storage backend without a configured bucket fails when the storage client is constructed; readiness then reports storage as `fail`. Use `STORAGE_BACKEND=filesystem` with a writable `FILESYSTEM_ROOT` for local runs.
- AI enabled without a default model, with a disallowed provider, or with a cloud provider without `AI_CLOUD_DATA_ALLOWED=true` raises a validation error.
