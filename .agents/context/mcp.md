# MCP servers for this project

Recommended Model Context Protocol (MCP) servers for this FastAPI/PostgreSQL/Redis
backend. Keep secrets in your local environment or `.env` (never commit them).

## Project-level OpenCode config snippet

Save as `opencode.json` in the repo root (or merge into your global config)
when you want to enable these servers:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "git": {
      "type": "local",
      "command": ["uvx", "mcp-server-git", "--repository", "."],
      "enabled": true
    },
    "redis": {
      "type": "local",
      "command": ["uvx", "mcp-redis"],
      "environment": { "REDIS_URL": "{env:REDIS_URL}" },
      "enabled": false
    }
  }
}
```

## Enabled by default

| Server | Purpose | Requirements |
| --- | --- | --- |
| `git` | Local git history, branches, diffs | none |

## Disabled by default (enable when the local service is available)

| Server | Purpose | Enable when | Requirements |
| --- | --- | --- | --- |
| `redis` | Inspect Redis (cache/channels) | local Redis running | `REDIS_URL` |

## Already available via the global user config

- `supabase` — Supabase project (DB, migrations, types, logs).
- `context7` — up-to-date library documentation.
- `umbrel` — user's Umbrel instance.

## Other MCP servers worth considering for this stack

- `grafana` / `sentry` — observability and error tracking.
- `gitlab` — drive GitLab pipelines/MRs (CI runs on GitLab).
- `docker` (official Docker MCP) — manage local containers when needed.

## Authentication and safety

- Redis: point env vars at your local dev instance only. Never at production.
- Read-only by default where possible; destructive DB actions require human
  execution and two-step verification (see `AGENTS.md`).
- Do not commit real tokens or production connection strings.
