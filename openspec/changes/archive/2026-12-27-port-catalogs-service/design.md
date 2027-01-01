# Design

## Context

See proposal.md for motivation. Current state, observed on disk:

- `src/platform/*` holds the reusable packages (`platform-abstractions`, `-core`, `-web`, `-security`, `-persistence-postgres`, `-messaging`, `-caching`, `-opentelemetry`, `-health-check`, `-openapi`, `-validation`, `-testing`, and others). No sample or test composes them into one running service.
- The root `pyproject.toml` references removed `building-blocks-*` and service members; `uv lock --check` fails.
- `deployments/docker-compose/configs/` already contains the realm JSON and the observability configs copied from the reference repo. The root `compose.yaml` has PostgreSQL, RabbitMQ, Redis, MongoDB and MinIO, and no Keycloak.
- `CLAUDE.md` still says reusable code lives in `src/building-blocks/`; the packages are now under `src/platform/`.
- Gaps found in the platform packages (from source, not from a running service): `CoreProvider` provides only the mediator-based bus classes and not the `CommandBus` and `QueryBus` protocols; nothing provides `DomainEventPublisher`, which the Postgres unit of work needs; handlers and behaviors must be provided at request scope by the service; no Alembic `env.py` template; no Keycloak container in `platform-testing`.

## Goals / Non-Goals

**Goals:**

- One service that composes the platform packages in the intended way, so later services copy a working pattern.
- Behavior equal to the reference where it is sound, and corrected where the reference is defective.
- Every layer testable without Docker (unit), and with real containers (integration, end to end).

**Non-Goals:**

- Generic scaffolding or a service generator.
- A Keycloak admin client or user management in the platform.
- Changes to platform APIs beyond the composition gaps above and the test-library additions.

## Decisions

### D1. Platform packages are the building blocks
Catalogs depends on the `platform-*` packages, not on a new `building-blocks` layer. `CLAUDE.md`, `AGENTS.md` and `docs/01` are updated to say so. Alternative: re-create `src/building-blocks/`. Rejected: it duplicates the platform and was removed on purpose.

### D2. Composition lives in the service
Catalogs provides the `CommandBus`/`QueryBus` aliases, a `DomainEventPublisher` built from the platform default publisher, and request-scoped behaviors in its service provider. Each aggregate owns its request-scoped services and handler registrations in `configuration.py`; the application composes these providers. If a second service needs the same shared glue, it is then promoted into `platform-core` in a later change. Alternative: fix the platform first. Rejected for this change to avoid unreviewed platform churn.

### D3. Layout of the service
```
src/services/catalogs/
  pyproject.toml
  src/catalogs/
    main.py, app.py, settings.py, cli.py, di.py, db.py
    brands/ categories/ suppliers/
      models/ (<aggregate>.py, value_objects/) · exceptions/{application,domain}/ · configuration.py · contracts/ · services/
    products/
      models/ (product, product_image, product_view, enums, value_objects/) · exceptions/{application,domain}/
      rules/ · dtos/v1/ · configuration.py
      features/<use_case>/v1/ (command|query, handler, endpoint, validator, events/domain|notification)
    shared/
      data/ (catalog_db_context.py, catalogs_migration_schema.py, column_types.py, migrations/)
      extensions/application_builder/{storage,infrastructure}.py · extensions/web_application/infrastructure.py
  tests/ unit/ integration/ dependency/ conftest.py
```
Aggregates derive from the platform `Aggregate` and are declarative SQLAlchemy classes (`VersionMixin`, `AuditMixin`, `Aggregate[int]`, `Base`), the pattern the platform's own tests use. Revised during apply: the first draft mapped plain classes imperatively, but the session interceptors (audit stamping, soft delete, optimistic versioning, id generation) and the repository filters key on the platform mixins and on primitive column types. Aggregate state is stored in primitive columns (stock, dimensions and product information are flattened, as in the reference tables). Value objects validate input at the aggregate boundary and are exposed back through read-only properties (`Product.stock`, `Product.dimensions`). Domain unit tests stay database-free because building a declarative instance needs no engine. Alternative: imperative mapping with value-object type decorators. Rejected: it would bypass the interceptors and the repository filter coercion.

Existence checks (`BrandChecker`, `CategoryChecker`, `SupplierChecker`) are async protocols, because the lookups are async. The platform `BusinessRule` is synchronous, so the three "should exist" rules expose `async def check()` and raise the not-found exception themselves; `Product.create` and the `change_brand|category|supplier` methods are therefore `async`.

Each reference aggregate owns its checker protocol under `contracts/` and its database-backed checker under `services/`, with registrations in that aggregate's `configuration.py`. Product owns registration of its handlers and domain-event handlers. Brands, categories and suppliers use the same `models/`, `models/value_objects/` and `exceptions/{application,domain}/` layout as products (their `domain/` packages are empty until a domain error exists); the reference trees for those three were not available, so the Products tree is the template. Shared persistence and migrations remain service-wide because SQLAlchemy's declarative models and platform unit of work share one metadata and transaction boundary.

Product's read row lives in `products/models/product_view.py`; the shared schema name, column types, DbContext-equivalent mapping registry and Alembic migrations live under `shared/data/`. The reference's shared `Extensions/` map to `shared/extensions/`: `application_builder/storage.py` and `infrastructure.py` register providers and health checks, and `web_application/infrastructure.py` applies web defaults and health endpoints. Authentication and authorization extensions arrive with group 8; the read DbContext, data seeder and `AggregateFuncOperation` arrive with the tasks that need them.

Feature directories follow the reference's domain-first structure and use Python snake_case names: `products/features/creating_product/v1/`, `products/features/getting_product_by_id/v1/`, and corresponding directories for the remaining product use cases. Keep each request, handler, endpoint, validator, and feature-specific event handlers within its own slice. Supplier integration-event handlers live under `suppliers/features/supplier_created/`, `supplier_updated/`, and `supplier_deleted/`, matching the reference's supplier feature ownership. Shared domain models and genuinely shared infrastructure remain outside individual slices.

### D4. Ids
Product, brand, category and supplier ids are 64-bit integers from the platform `SnowflakeIdGenerator`, as in the reference. They are stored as `BIGINT`. Alternative: UUID7. Rejected: the shared contracts fix `long` ids.

### D5. Reference defects are fixed, not ported
- `ChangeMaxStockThreshold` stores the new value; the available quantity must not exceed it.
- Stock may reach zero (available `>= 0`; thresholds `> 0`).
- `GET /products` reads `filters` and `sortOrder` separately.
- Product images are appended on create and update.
- `ProductUpdated` is raised on detail change.
- Replenish accepts `quantity`.
- Brand, Category and Supplier get no endpoints: the reference has none; suppliers are fed by integration events and seeding.
Each fix has a test named for the behavior. Alternative: port bug-for-bug. Rejected: it would encode known defects into specs and tests.

### D6. Authorization
Keycloak realm roles and client roles are the source of truth. Catalogs validates with `platform-security` `TokenValidator` (JWKS, issuer, audience `catalogs-microservice-client`) and maps routes to `require_roles`. Read: `catalogs:read`, `catalogs:read-write`, `admin`. Write: `catalogs:write`, `catalogs:read-write`, `admin`. The reference also checked scope and permission claims; those are not used because Keycloak client roles already carry the same information and the realm maps them (see the `access.catalogs` claim only as an extra). Reads are no longer anonymous (**BREAKING**, listed in the proposal). Alternative: keep list routes anonymous. Rejected: secure by default, and the reference gave no reason.

### D7. Events
Domain events are raised on the aggregate and collected by the unit of work. In the same transaction a domain-event handler writes the `product_views` row, and an `IntegrationEventMapper` converts the four contract events into outbox rows via `platform-messaging`. Other domain events are not mapped. Supplier events are consumed through the inbox, so redelivery is a no-op. The outbox is PostgreSQL-only, so Catalogs does not support SQLite.

### D8. Product view
The view is a table written by domain-event handlers, as in the reference, and read through a query with a left join to suppliers for fresh names. It is not a separate database. Alternative: a database view. Rejected: the reference stores a table, and handlers keep it explicit and testable.

### D9. Caching
Cache-aside at the handler level using the platform caching behavior with key `catalogs:product:{id}` and a five-minute absolute expiry. Invalidation runs after commit through the invalidate behavior. Memory cache in unit tests; Redis in integration tests.

### D10. Shared contracts
A new member `food-delivery-contracts` at `src/shared/contracts`, module `food_delivery_contracts`. Events subclass `IntegrationEventBase` from `platform-core`. Authorization constants and resource names are plain modules. Alternative: `src/services/shared`. Rejected: `CLAUDE.md` says Shared is not a service and `src/services` holds deployables only.

### D11. Tests
- Unit and integration tests live with the service (`CLAUDE.md`). Dependency-resolution tests are in `tests/dependency/`.
- End-to-end and load tests live in the root `tests/end-to-end/catalogs` and `tests/load/catalogs`; the latter uses Locust and is excluded from the default run by a marker.
- Fakers live in a member `tests/catalogs-testkit`, built on `polyfactory` and `faker`, so they are importable without sibling-module imports.
- The "shared test library" is `platform-testing`. Additions: a Keycloak container fixture (realm import from the deployments config), `login_as` helpers (password and client-credentials grants), a correlation-id transport wrapper, a hook to run hosted workers, and category markers `unit`, `integration`, `end_to_end`, `load`, `skip_ci`.
Alternative: a separate `tests-shared` package. Rejected: `platform-testing` already has the container, auth and factory pieces.

### D12. Keycloak deployment
A `keycloak` service in `compose.yaml` using `quay.io/keycloak/keycloak` pinned to a major version, `start-dev --import-realm`, the realm file mounted under `/opt/keycloak/data/import`, and every secret passed as an environment variable to fill the `${...}` placeholders (Keycloak replaces placeholders at startup import; verified with Context7 on Keycloak docs). It uses a named volume with the dev file database so state survives restarts, and `--import-realm` skips an existing realm. Alternatives: Postgres-backed Keycloak (heavier; deferred), or in-memory `dev-mem` (loses users on restart). The reference's `KC_FILE` variable is not a Keycloak option and is dropped, and the duplicated `API_GATEWAY_CLIENT_SECRET` entry is removed.

### D13. Infrastructure
Observability services move into compose profile `observability`. The Elasticsearch/Kibana pair and EventStore are left out (Catalogs does not use them). The reference's Kibana host name mismatch (`elastic-search` vs `elasticsearch`) is not carried over. The existing configs under `deployments/docker-compose/configs` are reused; paths in compose are updated to point at them.

### D14. Library verification
Keycloak import and placeholders were verified with Context7 (Keycloak docs). Alembic, `platform-*` and polyfactory usage is verified against the platform source in this repo; Alembic's async `env.py` pattern is re-checked with Context7 in task 6.1 before it is written.

## Risks / Trade-offs

- [First real composition of the platform packages may expose defects] → Build a thin vertical slice (create product, get product) first (group 5) and gate on an integration test before the remaining slices.
- [Placeholders in the realm JSON are not replaced if variables are unset] → Compose fails on missing variables (no defaults), and a Keycloak integration test checks a login.
- [Docker-dependent tests may skip silently] → CI sets the platform strict-mode flag; the final group runs the integration and end-to-end suites with strict mode on.
- [Existing `catalogs-parity-remaining` change conflicts with this rebuild] → It is left untouched and flagged; it must not be archived because its specs describe deleted code.
- [Stale docs] → Each group updates its own docs, and a docs search for removed paths is part of the final gate.
- [Breaking read auth] → Listed in the proposal; the BFF and gateway are out of scope and not yet present in `src`.
- [Large scope] → Ordered groups with verification per task; the vertical slice early lowers integration risk.

## Migration Plan

New service and new files; nothing to migrate in production. Roll back by reverting the change. Local developers recreate the Keycloak volume if the realm file changes (`--import-realm` does not re-import an existing realm); this is documented and no recipe removes volumes.
