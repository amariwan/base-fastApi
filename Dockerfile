FROM ghcr.io/astral-sh/uv:alpine AS base

USER root

ARG INSTALL_LIBREOFFICE="false"

RUN apk add --no-cache \
  ca-certificates \
  tzdata \
  curl

# ============================================================================
# BUILDER
# ============================================================================
FROM base AS builder

WORKDIR /build
COPY . .

ARG SERVICE_NAME=""

RUN if [ -n "${SERVICE_NAME}" ]; then \
  services_dir="src/app/services"; \
  test -d "${services_dir}/${SERVICE_NAME}" || exit 1; \
  find "${services_dir}" -mindepth 1 -maxdepth 1 -type d ! -name "${SERVICE_NAME}" -exec rm -rf {} +; \
  fi

# ============================================================================
# FINAL
# ============================================================================
FROM base AS final

ENV PYTHONPATH=/app/src

WORKDIR /app

# user setup (Alpine: addgroup/adduser)
RUN addgroup -S containeruser \
  && adduser -S -G containeruser containeruser \
  && chown containeruser:containeruser /app
USER containeruser

# deps first, so the layer is cached independently of source changes
COPY --chown=containeruser:containeruser pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# app
COPY --from=builder --chown=containeruser:containeruser /build /app
RUN uv sync --frozen --no-dev

WORKDIR /app

EXPOSE 5000

CMD ["/app/.venv/bin/uvicorn", "app.asgi:app", "--host", "0.0.0.0", "--port", "5000"]
