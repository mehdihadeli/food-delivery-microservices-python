# syntax=docker/dockerfile:1

# Builds any service of the workspace:
#   docker build --build-arg SERVICE=catalogs --file docker/Dockerfile .
# The uv image ships Python 3.13 and uv for linux/amd64 and linux/arm64.
# Pin to a digest before production use.
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

# Directory name under src/services; it is also the console script of the service.
ARG SERVICE=catalogs

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0 \
    SERVICE=${SERVICE} \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# uv needs every workspace member present to resolve the lock, so the source tree and the testkit
# member are copied. Docs, other tests and local state are excluded by .dockerignore.
COPY pyproject.toml uv.lock ./
COPY src ./src
COPY tests/catalogs-testkit ./tests/catalogs-testkit

# Non-editable install copies the workspace packages into the venv, so runtime does not depend on source layout.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --package "${SERVICE}" --no-dev --no-editable

RUN groupadd --system app \
    && useradd --system --gid app --uid 10001 --no-create-home app
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/alive', timeout=4)"]

# The CLI binds 127.0.0.1 by default, which is unreachable from outside the container.
CMD ["sh", "-c", "exec \"$SERVICE\" serve --host 0.0.0.0 --port 8000"]
