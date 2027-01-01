# just Tasks

[just](https://just.systems/) runs the project's commands. The recipes live in the [justfile](../justfile) at the repository root. Run `just --list` to see them all.

## Recipes

| Recipe                                | Aliases | Runs                                                                               | Purpose                                                                               |
| ------------------------------------- | ------- | ---------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| `just sync`                           | `s`     | `uv sync --all-packages --all-groups`                                              | Install every workspace package and dependency group.                                 |
| `just lint`                           | `l`     | `lint-python`, `lint-toml`, `format-check`                                         | Run every linter and format check without changing files.                             |
| `just lint-python`                    |         | `ruff check .`                                                                     | Lint Python without changing files.                                                   |
| `just lint-toml`                      |         | `tombi lint .`                                                                     | Lint TOML without changing files.                                                     |
| `just lint-fix`                       |         | `ruff check --fix-only .`                                                          | Apply Ruff lint fixes. Unfixable violations are left for `lint-python`.               |
| `just format-check`                   |         | `format-check-python`, `format-check-toml`, `format-check-prettier`                | Check formatting of every file without changing it.                                   |
| `just format-check-python`            |         | `ruff format --check .`                                                            | Check Python formatting.                                                              |
| `just format-check-toml`              |         | `tombi format --check .`                                                           | Check TOML formatting.                                                                |
| `just format-check-prettier`          |         | `npx --yes prettier@3.6.2 --check .`                                               | Check supported non-Python files.                                                     |
| `just format`                         |         | `lint-fix`, `format-python`, `format-toml`, `format-prettier`                      | Apply lint fixes and every formatter in write mode. Modifies files.                   |
| `just format-python`                  |         | `ruff format .`                                                                    | Format Python in place.                                                               |
| `just format-toml`                    |         | `tombi format .`                                                                   | Format TOML in place.                                                                 |
| `just format-prettier`                |         | `npx --yes prettier@3.6.2 --write .`                                               | Format supported non-Python files in place.                                           |
| `just type-check`                     | `tc`    | `ty check .`                                                                       | Type check the workspace with ty.                                                     |
| `just type-check-concise`             |         | `ty check --output-format=concise .`                                               | One diagnostic per line.                                                              |
| `just type-check-watch`               |         | `ty check --watch .`                                                               | Re-check on file changes.                                                             |
| `just qa`                             |         | `format`, `lint`, `type-check`, `test`                                             | Apply fixes and formatting, then lint, type check, and test. Modifies files.          |
| `just test *ARGS`                     | `t`     | `python -m pytest {{ARGS}}`                                                        | Run tests. Extra arguments are passed to pytest.                                      |
| `just test-platform *ARGS`            |         | `python -m pytest --no-cov src/platform {{ARGS}}`                                  | Run every `src/platform` package test. Docker tests skip when Docker is unavailable.  |
| `just test-platform-unit *ARGS`       |         | `python -m pytest --no-cov src/platform -m "not integration" {{ARGS}}`             | Run platform tests that need no Docker.                                               |
| `just test-loud *ARGS`                |         | `python -m pytest --log-cli-level=DEBUG {{ARGS}}`                                  | Run tests with live debug logs.                                                       |
| `just testall`                        |         | `python -m pytest` on Python 3.13 and 3.14                                         | Run tests on every supported Python version.                                          |
| `just pdb *ARGS`                      |         | `python -m pytest --pdb --maxfail=10 {{ARGS}}`                                     | Drop into the debugger on failure.                                                    |
| `just coverage`                       |         | `pytest` on 3.13, then `pytest --cov-append` on 3.14, followed by coverage reports | Coverage across supported versions.                                                   |
| `just lock`                           |         | `uv lock`                                                                          | Refresh the lockfile without upgrading existing dependencies.                         |
| `just lock-check`                     |         | `uv lock --check`                                                                  | Fail if `uv.lock` is out of date.                                                     |
| `just update`                         |         | `uv lock --upgrade`                                                                | Upgrade every locked dependency.                                                      |
| `just audit`                          |         | `uv sync --locked --all-packages --group audit` then `uv run pip-audit`            | Scan locked dependencies for known vulnerabilities.                                   |
| `just db-upgrade [SERVICE]`           |         | `uv run --package SERVICE SERVICE migrate`                                         | Apply pending migrations of a service (default `catalogs`).                           |
| `just db-check [SERVICE]`             |         | `uv run --package SERVICE SERVICE migrate --check`                                 | Check a service's metadata for migration drift.                                       |
| `just seed [SERVICE]`                 |         | `uv run --package SERVICE SERVICE seed`                                            | Load sample data. Safe to repeat; refuses when `ENVIRONMENT=production`.              |
| `just prek-install`                   |         | `uv run prek install`                                                              | Install the git hook.                                                                 |
| `just dev [SERVICE]`                  |         | `uv run --package SERVICE SERVICE serve`                                           | Run a service API (default `catalogs`).                                               |
| `just load-catalogs *ARGS`            |         | `uv run --group load locust -f tests/load/catalogs/locustfile.py --host http://127.0.0.1:8000 {{ARGS}}` | Run the Catalogs Locust scenario against a running API. Set `CATALOGS_LOAD_BEARER_TOKEN` to include product reads. Not part of the pytest run. |
| `just docker-up`                      |         | `docker compose up --build --detach`                                               | Build and start the API and PostgreSQL containers.                                    |
| `just docker-down`                    |         | `docker compose down`                                                              | Stop the containers and keep the database volume.                                     |
| `just infra-up`                       |         | `docker compose up --detach --wait db rabbitmq redis mongo minio keycloak`         | Start PostgreSQL, RabbitMQ, Redis, MongoDB, MinIO, and Keycloak and wait until each is healthy. |
| `just infra-observability-up`         |         | `docker compose --profile observability up --detach --wait`                        | Start the infrastructure plus the collector, Jaeger, Zipkin, Prometheus, Grafana, Tempo, and Loki. |
| `just infra-down`                     |         | `docker compose stop`                                                              | Stop all compose containers without removing them or their volumes.                   |
| `just infra-logs [SERVICES]`          |         | `docker compose logs --follow --tail 100 [SERVICES]`                               | Follow logs for all services, or only the named ones.                                 |
| `just docker-build [SERVICE]`         |         | `docker build --file docker/Dockerfile --build-arg SERVICE=SERVICE --tag SERVICE:latest .` | Build a service image for the local architecture (default `catalogs`).       |
| `just docker-publish-multiarch IMAGE` |         | `docker buildx build --platform linux/amd64,linux/arm64 ... --push .`              | Build and push a multi-arch image. Pushes to a registry.                              |
| `just check`                          |         | `lock-check`, `lint`, `type-check`, `test`                                         | Full local gate, read-only. Run before every push.                                    |
| `just docs-serve`                     | `d`     | `zensical serve` (docs group)                                                      | Serve the docs locally with live reload.                                              |
| `just docs-build`                     |         | `zensical build --clean` (docs group)                                              | Build the docs.                                                                       |
| `just build`                          | `b`     | Removes `build/` and `dist/`, then `uv build --all-packages`                       | Build every workspace package.                                                        |
| `just release`                        |         | `uv run scripts/release.py`                                                        | Tag, push, and create a GitHub release.                                               |
| `just publish`                        |         | `uv build --all-packages` then `uv publish`                                        | Manual publish to PyPI. CI normally handles this.                                     |
| `just clean`                          | `c`     | `clean-build`, `clean-pyc`, `clean-test`                                           | Remove build, bytecode, and test artifacts.                                           |

Recipes that call Python tools use `--python=3.13`. Prettier recipes require Node.js and npm's `npx`; the first run may download the pinned version. Prettier ignores `.gitignore` and `.prettierignore`, including installed agent skills. Tombi is installed by `just sync` and respects ignore files. `check` never modifies files; use `just format` only when you intend to change files. Lint and format run in dependency order: Ruff lint fixes run before Ruff formatting because fixes can change layout.

## Common workflows

First clone:

```bash
just sync
just prek-install
just check
```

Checking lint and formatting, then fixing:

```bash
just lint
just format
```

Run a single linter or formatter:

```bash
just lint-toml
just format-prettier
```

Running one test file or test:

```bash
just test src/services/catalogs/tests -k products
```

Run with live debug logging (use `--no-cov` for a focused run):

```bash
just test-loud --no-cov src/services/catalogs/tests -k products
```

Debugging a failing test:

```bash
just pdb src/services/catalogs/tests -k products
```

Before pushing:

```bash
just check
```

## Raw commands

Each recipe is a thin wrapper. Run the same commands directly when you need extra flags:

```bash
uv sync --all-packages --all-groups
uv run --python=3.13 ruff check .
uv run --python=3.13 ruff format --check .
uv run --python=3.13 tombi lint .
uv run --python=3.13 tombi format --check .
npx --yes prettier@3.6.2 --check .
uv run --python=3.13 ty check .
uv run --python=3.13 python -m pytest
uv run --python=3.13 python -m pytest --log-cli-level=DEBUG
uv lock
uv lock --check
uv lock --upgrade
uv run --package catalogs catalogs serve
```

## Reference Template Differences

The reference application's Makefile also includes schema documentation and
database migration and reset tasks. This workspace does not configure those
tools or migration infrastructure, so it does not provide equivalent recipes.
See [SQLAlchemy](16_sqlalchemy.md#schema) for the current schema limitations.

## Docker

The local stack runs the catalogs API against PostgreSQL, RabbitMQ, Redis, and Keycloak, plus MongoDB and MinIO for services that use them. Setup:

```bash
cp .env.example .env   # then set POSTGRES_PASSWORD, RABBITMQ_*, REDIS_PASSWORD, MONGO_*, MINIO_ROOT_*, KEYCLOAK_*, GRAFANA_* (URL-safe characters only)
just infra-up          # PostgreSQL, RabbitMQ, Redis, MongoDB, MinIO, Keycloak; waits until healthy
just infra-observability-up  # the same plus collector, Jaeger, Zipkin, Prometheus, Grafana, Tempo, Loki
just docker-up         # full stack including the API at http://127.0.0.1:8000
just docker-down       # stop; the database volume is kept
just infra-down        # stop all containers; volumes are kept
just infra-logs redis  # follow logs for selected services
```

Every credential is required. Compose stops with a message naming the missing variable, so there are no default passwords.

Infrastructure ports bind to `127.0.0.1`: PostgreSQL 5432, RabbitMQ 5672 and management UI 15672, Redis 6379, MongoDB 27017, MinIO API 9000 and console 9001, Keycloak 8080 (management and health on 9080), Jaeger 16686, Zipkin 9411, Prometheus 9090, Grafana 3000, and the OTLP collector 4317 and 4318. Override with `POSTGRES_PORT`, `RABBITMQ_PORT`, `RABBITMQ_MANAGEMENT_PORT`, `REDIS_PORT`, `MONGO_PORT`, `KEYCLOAK_PORT`, or `KEYCLOAK_MANAGEMENT_PORT` in `.env`. On Windows, ports 5672 and 6379 can fall in reserved TCP ranges (check with `netsh interface ipv4 show excludedportrange protocol=tcp`); set `RABBITMQ_PORT` or `REDIS_PORT` to a free port in that case.

The API container runs `catalogs serve --host 0.0.0.0`. Do not remove volumes (`docker compose down -v`) without explicit approval. Keycloak imports the realm only when its `keycloak-data` volume has no realm, so a changed realm file needs a new volume (ask before removing one).

The realm file at `deployments/docker-compose/configs/food-delivery-microservices-realm.json` holds only `${...}` placeholders; the `KEYCLOAK_*` values in `.env` fill them at import. See [Catalogs and Keycloak](27_catalogs_and_keycloak.md).

Image builds are not verified in this environment unless the Docker daemon is running. Check `docker compose config` to validate `compose.yaml` without a daemon.

## Adding a recipe

Add the recipe to the `justfile`, keep it to one tool invocation where possible, and make `check` depend on other recipes rather than repeating their commands. Add a row to the table above.

## Troubleshooting

- `just: command not found`: install just, then restart the terminal so `PATH` picks it up.
- Commands use the wrong Python: run `just sync`. Recipes pin `--python=3.13`, so the interpreter must be installed for uv to find it.
- `just check` fails on `lock-check`: run `uv lock`, then commit the updated `uv.lock`.
