# Justfile for vertical-slice-monorepo

# Show available commands
list:
    @just --list

alias b := build
alias c := clean
alias d := docs-serve
alias t := test
alias tc := type-check
alias s := sync
alias l := lint

# Install every workspace package and dependency group
sync:
    uv sync --all-packages --all-groups

# Type check the workspace with ty
type-check:
    uv run --python=3.13 ty check .

# Type check with concise output (one diagnostic per line)
type-check-concise:
    uv run --python=3.13 ty check --output-format=concise .

# Type check in watch mode (rechecks on file changes)
type-check-watch:
    uv run --python=3.13 ty check --watch .

# Lint and check formatting of every file without changing it
lint: lint-python lint-toml format-check

# Lint Python with Ruff without changing files
lint-python:
    uv run --python=3.13 ruff check .

# Lint TOML files with Tombi without changing files
lint-toml:
    uv run --python=3.13 tombi lint .

# Apply Ruff lint fixes; leftover violations are reported by lint-python
lint-fix:
    uv run --python=3.13 ruff check --fix-only .

# Check formatting of every file without changing it
format-check: format-check-python format-check-toml format-check-prettier

# Check Python formatting with Ruff without changing files
format-check-python:
    uv run --python=3.13 ruff format --check .

# Check TOML formatting with Tombi without changing files
format-check-toml:
    uv run --python=3.13 tombi format --check .

# Check supported non-Python files with Prettier without changing them
format-check-prettier:
    npx --yes prettier@3.6.2 --check .

# Apply lint fixes, then format every file, in dependency order
format: lint-fix format-python format-toml format-prettier

# Format Python with Ruff; runs after lint-fix because fixes can change layout
format-python:
    uv run --python=3.13 ruff format .

# Format TOML files with Tombi
format-toml:
    uv run --python=3.13 tombi format .

# Format supported non-Python files with Prettier
format-prettier:
    npx --yes prettier@3.6.2 --write .

# Apply fixes and formatting, then lint, type check, and test
qa: format lint type-check test

# Run all the tests for all the supported Python versions
testall:
    uv run --python=3.13 python -m pytest
    uv run --python=3.14 python -m pytest

# Run all the tests, but allow for arguments to be passed
test *ARGS:
    @echo "Running with arg: {{ARGS}}"
    uv run --python=3.13 python -m pytest {{ARGS}}

# Run every platform package test without the workspace-wide coverage gate
test-platform *ARGS:
    uv run --python=3.13 python -m pytest --no-cov src/platform {{ARGS}}

# Run platform tests that need no Docker
test-platform-unit *ARGS:
    uv run --python=3.13 python -m pytest --no-cov src/platform -m "not integration" {{ARGS}}

# Run tests with live debug logging
test-loud *ARGS:
    uv run --python=3.13 python -m pytest --log-cli-level=DEBUG {{ARGS}}

# Run all the tests, but on failure, drop into the debugger
pdb *ARGS:
    @echo "Running with arg: {{ARGS}}"
    uv run --python=3.13 python -m pytest --pdb --maxfail=10 {{ARGS}}

# Run tests with coverage across all supported Python versions
coverage:
    uv run --python=3.13 pytest
    uv run --python=3.14 pytest --cov-append
    uv run --python=3.13 coverage report
    uv run --python=3.13 coverage html

# Fail if uv.lock is out of date with pyproject.toml
lock-check:
    uv lock --check

# Refresh uv.lock without upgrading existing dependencies
lock:
    uv lock

# Upgrade every locked dependency
update:
    uv lock --upgrade

# Scan locked dependencies for known vulnerabilities
audit:
    uv sync --locked --all-packages --group audit
    uv run pip-audit

# Install the prek git hook
prek-install:
    uv run prek install

# Run a service API (default: catalogs)
dev SERVICE="catalogs":
    uv run --package {{SERVICE}} {{SERVICE}} serve

# Run the Catalogs Locust scenario against a running API (pass Locust args, e.g. -u 10 -r 2 -t 1m --headless)
load-catalogs *ARGS:
    uv run --group load locust -f tests/load/catalogs/locustfile.py --host http://127.0.0.1:8000 {{ARGS}}

# Build and start the API and PostgreSQL containers in the background
docker-up:
    docker compose up --build --detach

# Stop the containers; keeps the database volume
docker-down:
    docker compose down

# Start PostgreSQL, RabbitMQ, Redis, MongoDB, MinIO, and Keycloak and wait until each reports healthy
infra-up:
    docker compose up --detach --wait db rabbitmq redis mongo minio keycloak

# Start the infrastructure plus Jaeger, Prometheus, Grafana and the OTLP collector
infra-observability-up:
    docker compose --profile observability up --detach --wait

# Stop all compose containers without removing them or their volumes
infra-down:
    docker compose stop

# Follow container logs; pass service names to filter (e.g. just infra-logs redis)
infra-logs *SERVICES:
    docker compose logs --follow --tail 100 {{SERVICES}}

# Build a service image for the local architecture (default: catalogs)
docker-build SERVICE="catalogs":
    docker build --file docker/Dockerfile --build-arg SERVICE={{SERVICE}} --tag {{SERVICE}}:latest .

# Build and push a multi-arch (linux/amd64, linux/arm64) image. Pushes to IMAGE; requires registry login.
docker-publish-multiarch IMAGE:
    docker buildx build --platform linux/amd64,linux/arm64 --file docker/Dockerfile --tag {{IMAGE}} --push .

# Upgrade a service database to the latest revision (default: catalogs)
db-upgrade SERVICE="catalogs":
    uv run --package {{SERVICE}} {{SERVICE}} migrate

# Check whether a service database is at the latest migration (default: catalogs)
db-check SERVICE="catalogs":
    uv run --package {{SERVICE}} {{SERVICE}} migrate --check

# Load sample data for a service (safe to repeat; refuses production)
seed SERVICE="catalogs":
    uv run --package {{SERVICE}} {{SERVICE}} seed

# Full local gate
check: lock-check lint type-check test

# Serve docs locally with live reload
docs-serve:
    -lsof -ti :8000 | xargs kill
    uv run --group docs zensical serve

# Build docs (strict mode, fails on warnings)
docs-build:
    uv run --group docs zensical build --clean

# Build every workspace package, useful for checking that packaging is correct
build:
    rm -rf build
    rm -rf dist
    uv build --all-packages

# Tag, push, and create a GitHub release
release:
    uv run scripts/release.py

# Remove all build, test, coverage and Python artifacts
clean: clean-build clean-pyc clean-test

# Remove build artifacts
clean-build:
    rm -fr build/
    rm -fr dist/
    rm -fr .eggs/
    find . -name '*.egg-info' -exec rm -fr {} +
    find . -name '*.egg' -exec rm -f {} +

# Remove Python file artifacts
clean-pyc:
    find . -name '*.pyc' -exec rm -f {} +
    find . -name '*.pyo' -exec rm -f {} +
    find . -name '*~' -exec rm -f {} +
    find . -name '__pycache__' -not -path './.venv/*' -exec rm -fr {} +

# Remove test and coverage artifacts
clean-test:
    rm -f .coverage
    rm -f .coverage.*
    rm -fr htmlcov/
    rm -fr .pytest_cache

# Publish to PyPI (manual alternative to GitHub Actions)
publish:
    uv build --all-packages
    uv publish
