# Catalogs

Products, brands, categories and suppliers. Reference context: `Services/Catalogs`.

Status: ported. Product routes, PostgreSQL persistence, RabbitMQ messaging, Redis caching and Keycloak authorization are implemented. Setup and the step-by-step guide are in [docs/27_catalogs_and_keycloak.md](../../../docs/27_catalogs_and_keycloak.md).

## Routes

All routes are under `/api/v1`.

| Method | Path | Role |
| --- | --- | --- |
| GET | `/products` | read |
| GET | `/products/{product_id}` | read |
| GET | `/products/products-view/{page}/{pageSize}` | read |
| POST | `/products` | write |
| POST | `/products/{product_id}` | write |
| POST | `/products/{product_id}/replenish-stock` | write |
| POST | `/products/{product_id}/debit-stock` | write |

Health endpoints: `/alive` (liveness, returns 200 under normal load) and `/health` (readiness, checks every dependency). `/health` returns 503 when host memory is under pressure, even if the API is serving requests.

## Settings

Read from environment variables. Nested keys use `__`.

| Prefix | Owner | Purpose |
| --- | --- | --- |
| `CATALOGS_` | `CatalogsSettings` | `ENVIRONMENT`, `WORKER_ID` (0 to 1023, unique per instance), `MIGRATE_ON_STARTUP` (default `false`). |
| `POSTGRES_` | `platform-persistence-postgres` | Database connection. |
| `RABBITMQ_` | `platform-messaging` | `RABBITMQ_CONNECTION_STRING`, or `RABBITMQ_HOST` with port, username, password and virtual host. One of the two is required. |
| `CACHE_` | `platform-cache` | Redis cache settings. |
| `KEYCLOAK_` | `platform-security` | `KEYCLOAK_SERVER_URL`, `KEYCLOAK_REALM`. The audience is fixed to `catalogs-microservice-client`. |
| `CORS_` | `platform-web` | `CORS_ALLOWED_ORIGINS` is a JSON list, for example `CORS_ALLOWED_ORIGINS='["https://shop.example.com"]'`. It is required outside Development and Test. |
| `RATE_LIMIT_` | `platform-web` | Fixed-window limit per client IP (default 100 per 60 seconds, in memory per process). |
| `HEALTH_` | `platform-health-check` | Health check thresholds and paths. |
| `TELEMETRY_` | platform telemetry | OpenTelemetry settings. |

Keep secrets in the ignored `.env` file or the process environment. Do not commit them. Host-only overrides such as `RABBITMQ_HOST` and `CORS_ALLOWED_ORIGINS` are exported for the process and not saved to `.env`.

## Commands

Run from the workspace root. Load `.env` into the shell first, as in [docs/15_just_tasks.md](../../../docs/15_just_tasks.md).

```bash
set -a; source .env; set +a
export RABBITMQ_HOST=127.0.0.1
export CORS_ALLOWED_ORIGINS='["http://localhost:3000"]'

just db-upgrade   # apply Alembic migrations
just db-check     # check that the models match the migrations
just dev          # run the API on http://127.0.0.1:8000
```

Load test (the API must be running): see [tests/load/catalogs](../../../tests/load/catalogs). The scenario reads a bearer token from `CATALOGS_LOAD_BEARER_TOKEN`.

```bash
just load-catalogs -u 1 -r 1 -t 1m --headless
```

## Authorization

Send `Authorization: Bearer <access-token>`. Tokens are validated for signature, issuer, audience and lifetime.

- Read routes accept `catalogs:read`, `catalogs:read-write` or `admin`.
- Write routes accept `catalogs:write`, `catalogs:read-write` or `admin`.
- A missing or invalid token returns `401`. A valid token without a required role returns `403`.
