# Development Setup

This page summarizes local setup. The maintained, step-by-step version is the [Quickstart](../guides/quickstart.md); configuration details live in [Configuration](../guides/configuration.md).

## Requirements

- Python 3.12+ (`requires-python` in `pyproject.toml`; tooling targets 3.13)
- [`uv`](https://docs.astral.sh/uv/)
- Optional: [`just`](https://just.systems/) task runner

## Setup

Run commands from the repository root (not a `backend/` subdirectory):

```bash
uv sync --group dev
```

Optional backends install on demand:

```bash
uv sync --extra redis
uv sync --extra celery
```

## Configuration

No `.env` is required to start: database, AI, and channels are disabled by default. Storage defaults to the S3 backend, so set the filesystem backend for a fully green local readiness check. To start from the commented template:

```bash
cp .env.example .env
```

Review it before starting. `.env.example` contains placeholders and differs from code defaults in several values (for example `API_PREFIX=/api/v1` and `STORAGE_BACKEND=s3`). For local storage without S3, set:

```bash
STORAGE_BACKEND=filesystem
FILESYSTEM_ROOT=./data
```

## Run

```bash
just dev            # fastapi dev src/app/asgi.py --port 5000
just dev-uvicorn    # uvicorn with reload in development
```

Without `just`:

```bash
uv run -m fastapi dev src/app/asgi.py --port 5000
```

## Smoke tests

Health routes exist at the root **and** under the API prefix:

```bash
curl -sS http://127.0.0.1:5000/health
curl -sS http://127.0.0.1:5000/health/live
curl -sS http://127.0.0.1:5000/api/docs   # OpenAPI UI with the default /api prefix
```

A `404` on `/health` usually means the server is not running or a different port/host is in use. With the default settings, `/health` is valid.

## Tests and quality gates

```bash
just test-unit
just test-integration
just test-e2e
just lint
just mypy
just pyright
just test-cov
just check
```

Markers (`unit`, `integration`, `e2e`) are assigned by `tests/conftest.py` for tests under `tests/`. Unit-style tests are also co-located with the code as `*_test.py`; target them explicitly with `just test src/app`.

## Common problems

| Problem | Fix |
| --- | --- |
| Import errors | Run `uv sync --group dev` from the repository root |
| Docs at an unexpected URL | Check `API_PREFIX` in `.env` |
| Storage probe failure | `STORAGE_BACKEND=s3` without S3 configuration; use `filesystem` locally |
| Database errors | Either configure a reachable database or leave `DB_ENABLED=false` |
| CORS errors in a browser | Set `CORS_ALLOWED_ORIGINS` to the frontend origin |

## Related documentation

- [Quickstart](../guides/quickstart.md)
- [Configuration](../guides/configuration.md)
- [Deployment](../guides/deployment.md)
- [Profiling middleware](../Middleware/Profiler.md)
