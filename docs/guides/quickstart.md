# Quickstart

## Requirements

| Tool | Requirement | Notes |
| --- | --- | --- |
| Python | 3.12+ | `requires-python = ">=3.12"` in `pyproject.toml` |
| [`uv`](https://docs.astral.sh/uv/) | Current release | Environment and dependency management |
| [`just`](https://just.systems/) | Optional | All recipes are thin wrappers around `uv` commands |
| Git | Any recent version | |
| Node.js + npm | Optional | Required by `just pyright` (Pyright is distributed through npm) |

Ruff and Pyright are configured for Python 3.13. Python 3.12 is supported by the project metadata; using 3.13 avoids tooling/version drift.

## Install

```bash
git clone https://github.com/amariwan/base-fastApi.git
cd base-fastApi
uv sync --group dev
```

Optional extras install only when you use the corresponding backend:

```bash
uv sync --extra redis    # Redis cache or channel layer
uv sync --extra celery   # Celery email enqueueing
```

## Configure

The application runs with code defaults and **no `.env` file**: database, AI, and channels are disabled; cache is in-memory; email is console.

To use the fully commented example:

```bash
cp .env.example .env
```

Review it first. `.env.example` is a template with placeholders and some values that differ from code defaults (for example `API_PREFIX=/api/v1`, `STORAGE_BACKEND=s3`, and signature validation flags). It is not a production configuration.

[Configuration reference →](configuration.md)

## Run

With `just`:

```bash
just dev           # fastapi dev src/app/asgi.py --port 5000 (live reload in development)
just dev-uvicorn   # uvicorn with --reload in development
just prod          # gunicorn + Uvicorn workers
```

Without `just`:

```bash
uv run -m fastapi dev src/app/asgi.py --port 5000
```

`HOST` and `PORT` are read from the environment; the defaults are `0.0.0.0` and `5000`.

## Verify

| Endpoint | URL with default `API_PREFIX=/api` |
| --- | --- |
| Swagger UI | `http://localhost:5000/api/docs` |
| ReDoc | `http://localhost:5000/api/redoc` |
| OpenAPI JSON | `http://localhost:5000/api/openapi.json` |
| Liveness | `http://localhost:5000/health/live` |
| Readiness | `http://localhost:5000/health/ready` |
| Root health | `http://localhost:5000/health` |

Health routes are registered both at the root and under a non-empty API prefix, so `/api/health` also works. If you copied `.env.example`, the prefix is `/api/v1` and the docs URL is `http://localhost:5000/api/v1/docs`.

Smoke test:

```bash
curl -sS http://127.0.0.1:5000/health/live
curl -sS http://127.0.0.1:5000/health | python -m json.tool
```

`/health/live` returns `200` as long as the process is up. `/health` is a readiness check: it returns `503` when any dependency check fails. With no configuration at all, the database is `skipped` but storage is `fail`, because `STORAGE_BACKEND` defaults to `s3` without credentials. For a fully green local readiness check, set:

```bash
STORAGE_BACKEND=filesystem
FILESYSTEM_ROOT=./data
```

## Testing

```bash
just test              # pytest -q with the configured discovery
just test-unit         # marker: unit
just test-integration  # marker: integration
just test-e2e          # marker: e2e
just test-cov          # unit + e2e with coverage, 75% gate
just test tests/e2e/test_core.py
just test -k "health"
```

Discovery and markers come from `pytest.ini` plus `tests/conftest.py`:

- `pytest.ini` sets `testpaths = tests` (it takes precedence over the pytest section in `pyproject.toml`).
- `tests/conftest.py` assigns `e2e`, `integration`, or `unit` markers by path for tests under `tests/`.
- Co-located `src/app/**/*_test.py` modules are collected when targeted explicitly:

```bash
just test src/app            # 300+ co-located tests
just test src/app/core/core_auth
```

Run the smallest relevant scope first, then widen it. External services are disabled by default, so most tests need no credentials.

## Quality checks

```bash
just lint     # ruff check + ruff format --check
just pyright  # pyright src tests
just check    # lint + pyright + all tests
```

`just fix` applies Ruff fixes and formatting. Review its diff before committing.

## Docker

```bash
docker build -t base-fastapi .
docker run --rm -p 5000:5000 --env-file .env base-fastapi
```

The image exposes port 5000 and runs `uvicorn app.asgi:app`. See [Deployment](deployment.md) for the current Dockerfile caveats.

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| `404` on `/health` | You requested a path outside the mounted routes; try `/health` or `/api/health` |
| Docs at an unexpected URL | `API_PREFIX` differs from the default; check `.env` |
| `401` on `/whoami` | No Bearer token, or auth is enabled without a configured IdP |
| Storage check fails | `STORAGE_BACKEND=s3` without S3 settings; set `STORAGE_BACKEND=filesystem` locally |
| DB check fails or startup hangs | `DB_ENABLED=true` without reachable database settings |
| Import errors in tests | Run `uv sync --group dev` from the repository root |
