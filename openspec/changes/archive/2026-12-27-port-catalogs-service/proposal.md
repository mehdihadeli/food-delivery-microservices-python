## Why

The reference .NET solution has a Catalogs microservice, a shared-contracts library, a shared test library, and Keycloak plus observability deployment configs. The Python workspace currently has none of them on disk: `src/services/` is empty, the old `building-blocks-*` packages are gone, and the root `pyproject.toml` still references them, so `uv lock` fails. The reusable packages now live in `src/platform/*`, and no service has yet composed them end to end. This change rebuilds Catalogs as the first real service on those packages, with its tests, contracts, Keycloak auth and local infrastructure.

## What Changes

- Repair the workspace so `uv lock`, `ruff`, `ty` and `pytest` run against `src/platform/*`, a new `src/services/catalogs` member, and a new shared-contracts member. Replace stale `catalogs`/`building-blocks` references in `justfile`, `compose.yaml`, `docker/Dockerfile` and `.env.example`.
- Add `food-delivery-contracts` (`src/shared/contracts`): integration events for Catalogs, Customers and Identity, the authorization constants (roles, policies, scopes, permissions) and Aspire-style resource names.
- Rebuild the Catalogs service in `src/services/catalogs`: Brand, Category, Supplier and Product domain models, value objects, business rules and domain events; the Product feature slices; SQLAlchemy models, Alembic migrations and the `product_views` read model; Redis cache-aside for product-by-id; transactional-outbox publishing of integration events; consumption of supplier events; a seed command; health checks and telemetry.
- Secure Catalogs with Keycloak-issued JWTs. Read routes require `catalogs:read`; write routes require `catalogs:write`. Admin users have both.
- Add Keycloak to the local infrastructure compose, importing the existing realm JSON with secrets taken from `.env`. Wire the OpenTelemetry collector, Jaeger, Zipkin, Prometheus, Grafana, Tempo and Loki from the existing configs.
- Add a shared test library by extending `platform-testing` (Keycloak container fixture, login helper, correlation-id propagation, test-category markers) and a `catalogs-testkit` member with fakers.
- Add Catalogs tests: unit, integration, dependency-resolution, end-to-end and load.
- Fix known .NET defects instead of porting them (see `design.md`): `ChangeMaxStockThreshold` ignoring its argument, stock that cannot reach zero, the `filters` query parameter never read, `AddProductImages` that adds nothing, `ProductUpdated` never raised, and the misnamed replenish field.
- **BREAKING**: product read routes now require a bearer token. The .NET `GET /products` and `GET /products-view/...` were anonymous.

## Capabilities

### New Capabilities

- `catalogs-domain-model`: Brand, Category, Supplier and Product aggregates, value objects, business rules, domain events and domain errors.
- `catalogs-products-api`: Product HTTP slices for create, update, get by id, list with filtering and paging, products view, debit stock and replenish stock.
- `catalogs-persistence`: relational schema, migrations, the product view read model, id generation and the seed command.
- `catalogs-integration-events`: outbox publishing of product events and consumption of supplier events.
- `catalogs-caching`: cached product-by-id reads and invalidation on writes.
- `catalogs-authorization`: Keycloak token validation and role policies for Catalogs routes.
- `catalogs-observability`: health endpoints, traces, metrics and logs for Catalogs.
- `shared-contracts`: the shared integration events and authorization constants used by all services.
- `keycloak-deployment`: the Keycloak compose service and the imported realm with secrets from `.env`.
- `service-test-support`: the shared test library, fakers, and the unit, integration, dependency, end-to-end and load test suites for Catalogs.
- `workspace-layout`: the workspace members, tooling configuration and task runner entries needed by the platform packages and services.

### Modified Capabilities

- `local-dev-infrastructure`: add Keycloak, the observability stack, and PostgreSQL databases for services to the requirements; the existing password, health check and volume rules continue to apply.

## Impact

- Code: new `src/shared/contracts`, `src/services/catalogs`, `tests/catalogs-testkit`, additions to `src/platform/testing`; root `pyproject.toml`, `justfile`, `compose.yaml`, `docker/Dockerfile`, `.env.example`, `deployments/docker-compose/**`.
- Dependencies: no new runtime libraries beyond those the platform packages already use, plus `alembic`. `uv.lock` is regenerated with `uv lock`. The Keycloak image is added to compose only.
- APIs: new `/api/v1/products` routes with 401 and 403 problem-details responses; the existing `/health` and `/alive` endpoints.
- Docs: `docs/01`, `02`, `03`, `10`, `15`, `16` and `README.md` are updated to match; `docs/10` is rewritten for the platform mediator and web helpers.
- Out of scope: Customers, Identity, Orders and other services; Brand and Category HTTP endpoints (the reference has none); the API gateway and BFFs; Cosmos DB emulator and Traefik; Kubernetes manifests; the older `catalogs-parity-remaining` change, which targets code that no longer exists and should be discarded rather than archived.
