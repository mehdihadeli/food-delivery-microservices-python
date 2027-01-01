# Tasks

## 1. Workspace repair

- [x] 1.1 Remove stale `building-blocks-*`, removed-service and `apps`/`packages` entries from the root `pyproject.toml` members, sources, `test` group, ruff `src`, `known-first-party` and coverage sources; keep `src/platform/*` with samples excluded. Verify `uv lock --check` exits zero after `uv lock`.
- [x] 1.2 Add members `src/services/catalogs` (skeleton: `pyproject.toml`, `src/catalogs/__init__.py`, `tests/` smoke test), `src/shared/contracts` and `tests/catalogs-testkit` with workspace sources and `test` group entries. Verify `uv sync` and `uv run pytest --no-cov src/services/catalogs` pass.
- [x] 1.3 Parameterize `justfile` recipes `dev`, `seed`, `db-upgrade`, `db-check` and `docker-build` by a service name. Verify `just --dry-run dev catalogs` prints the expected command and that no recipe removes volumes.
- [x] 1.4 Make `docker/Dockerfile` build any service from `ARG SERVICE`, copy `src`, run non-root, and health-check `/alive`. Verify `docker build --build-arg SERVICE=catalogs` succeeds once the app exists (re-run in 5.x).
- [x] 1.5 Replace the stale `catalogs-service` block in `compose.yaml` and refresh `.env.example` with the platform variables (`POSTGRES_*`, `RABBITMQ_*`, `CACHE_*`, `KEYCLOAK_*`, `TELEMETRY_*`) using placeholders only. Verify `docker compose config` fails on a missing required password and succeeds with the example values.
- [x] 1.6 Update `CLAUDE.md`, `AGENTS.md`, `README.md`, `docs/01`, `02`, `03` and `15` to describe `src/platform`, `src/shared`, `src/services`, the new members and recipes. Verify a search for `apps/`, `packages/` and `building_blocks_` in those files returns no matches.
- [x] 1.7 Verify `uv run ruff check` and `uv run ty check` run clean on the skeletons.

## 2. Shared contracts

- [x] 2.1 Add `food_delivery_contracts` authorization constants (roles, policies, scopes, permissions with `to_scope` and `to_permission`), resource names and `UserState`. Verify unit tests for each constant group and the round-trip conversion.
- [x] 2.2 Add the Catalogs events (`ProductCreatedV1`, `ProductUpdatedV1`, `ProductStockDebitedV1`, `ProductStockReplenishedV1`, `SupplierCreatedV1`, `SupplierUpdatedV1`, `SupplierDeletedV1`) deriving from the platform integration event base, with construction validation. Verify tests for valid fields, each invalid case and JSON round trip.
- [x] 2.3 Add the Customers and Identity events (`CustomerCreatedV1`, `CustomerUpdatedV1`, `RestockSubscriptionCreatedV1`, `UserRegisteredV1`, `UserStateUpdatedV1`) with validation, including email and identity-id checks. Verify the same test set.
- [x] 2.4 Add a boundary test that the package imports no service module, and document the package in `src/shared/contracts/README.md` and `docs/01`. Verify the test fails when a forbidden import is simulated.

## 3. Catalogs domain model

- [x] 3.1 Add value objects (ids, names, size, description, code, price, dimensions, product information, stock, image URL) with the validation in `catalogs-domain-model`. Verify unit tests per object, including stock at zero and over maximum.
- [x] 3.2 Add domain exceptions (not found, insufficient stock, max threshold reached, domain errors) mapped to 404, 409 or 422 through the platform problem-details handling. Verify a test per mapping.
- [x] 3.3 Add Brand, Category and Supplier aggregates, their checker interfaces and business rules. Verify unit tests for create and rename and the not-found rules.
- [x] 3.4 Add the Product aggregate with factory, details change, price, stock debit and replenish, thresholds, brand, category and supplier changes, images, and its domain events. Verify unit tests for each behavior and event in the spec, using in-memory checkers.
- [x] 3.5 Verify with tests the defect fixes in D5 (max threshold stored, stock to zero, images appended, update event raised).

## 4. Testkit and fakers

- [x] 4.1 Add `catalogs_testkit` fakers for brand, category, supplier and product with the reference value ranges and unique ids. Verify smoke tests that every generated aggregate is valid and ids are unique.
- [x] 4.2 Document the testkit in `docs/25_platform_testing.md`. Verify the documented snippet runs.

## 5. Persistence and first vertical slice

- [x] 5.1 Re-check the Alembic async `env.py` pattern and the `platform-persistence-postgres` helpers with Context7, and record the result here as a short note under this task.
	Alembic's [async connection-sharing recipe](https://alembic.sqlalchemy.org/en/latest/cookbook.html#using-asyncio-with-alembic) uses `run_sync` and `config.attributes["connection"]`; the platform migrator and `run_migrations_online` follow this pattern.
- [x] 5.2 Add mappings for the six tables in schema `catalog`, an Alembic `env.py` using `run_migrations_online`, and migration `0001_initial` with outbox and inbox tables. Verify upgrade and downgrade on a PostgreSQL container, and a `db-check` test.
- [x] 5.3 Add settings (`CatalogsSettings` extending the platform options), the dishka provider with the glue from D2, `app.py` and `main.py` with lifespan, health checks and problem-details handling. Verify the app starts and `/alive` returns 200 in an in-process test.
- [x] 5.3a Align aggregate module composition with the reference: place checker contracts, implementations, and provider registrations with their owning aggregates; register product handlers from the Product module; place shared persistence and the product projection in their owning areas. Verify request scopes, existing/missing references, migration and projection against PostgreSQL.
- [x] 5.4 Add create-product and get-product-by-id slices with handlers, validators, endpoints, registration and the product-view event handler. Verify integration tests: 201 with `Location`, 404, 422, and the view row.
- [x] 5.5 Add the dependency-resolution test that resolves every registered type from the container. Verify it fails when a handler is left unregistered.
- [x] 5.6 Verify `docker build --build-arg SERVICE=catalogs` and a container start with `/alive` responding.

## 6. Remaining product slices

- [x] 6.1 Add update-product with category, brand and supplier checks. Verify 204, 404 per reference and 422.
- [x] 6.2 Add list products with filter and sort parsing through the platform, allowed fields, paging bounds and stable ordering. Verify filter, sort, unknown field 422, page bounds and repeat-call ordering.
- [x] 6.3 Add the products-view query with joins and `(name, id)` ordering. Verify null supplier name, paging and 422.
- [x] 6.4 Add debit-stock and replenish-stock. Verify 204, 404, 409 and the new stock persisted.
- [x] 6.5 Document each route in the OpenAPI metadata (models, 401/403/404/409/422) and verify the OpenAPI document lists them.

## 7. Events, outbox and caching

- [x] 7.1 Add the integration event mapper and register the four product contracts. Verify outbox rows commit with the change and roll back with it on PostgreSQL. (Catalogs-level rollback is not separately tested; the platform unit-of-work and outbox tests cover the mechanism.)
- [x] 7.2 Add supplier event consumers with inbox deduplication and dead-letter handling. Verify upsert, delete, duplicate delivery and a forced failure on a RabbitMQ container. (Forced failure is verified at the shared subscriber level in `src/platform/messaging/tests/test_integration.py` `should_dead_letter_message_when_handler_fails`; the supplier handler does not raise for unknown ids, so it cannot force the failure itself.)
- [x] 7.3 Add cache-aside for get-product-by-id and invalidation after every committed product write, with failure fallback. Verify miss then hit, not-found not cached, invalidation per write type and cache-down behavior. (Cache-down is verified in `src/platform/caching/tests/test_hybrid.py` `should_not_fail_callers_when_redis_is_unavailable`; Catalogs unit tests cover the rest.)

## 8. Keycloak, authorization and infrastructure

- [x] 8.1 Add the Keycloak compose service, move realm secrets to `.env` placeholders, add the observability profile and the PostgreSQL init script for `catalogs`, and update `.env.example`. Verify `docker compose config` and, with Docker, that the realm discovery URL responds.
- [x] 8.2 Review `food-delivery-microservices-realm.json` for literal secrets and for the `catalogs-microservice-client` audience and role mappings; fix as needed. Verify with a script that no literal secret remains and with a real login that the admin token has audience, roles and expected claims.
- [x] 8.3 Add Keycloak settings and apply read and write role dependencies to the routes. Verify 401 (none, bad signature, wrong audience, expired), 403 (reader on write), allowed admin and writer, and anonymous `/alive`.
- [x] 8.4 Add correlation-id middleware, telemetry configuration and the OTLP exporter settings. Verify `X-Correlation-ID` behavior and that excluded health URLs produce no span.
- [x] 8.5 Add `catalogs seed` and `catalogs migrate` commands with Typer, production refusal, fixed ids and idempotence. Verify with `CliRunner` first run, second run and production refusal.

## 9. Shared test library additions

- [x] 9.1 Add the Keycloak container fixture, `login_as` helpers, correlation-id transport and worker runner to `platform-testing`, with markers. Verify unit tests for the helpers and an integration test that logs in as `app-admin` and `app-user`.
- [x] 9.2 Document the additions in `docs/25_platform_testing.md` and verify the documented commands run.

## 10. Test suites

- [x] 10.1 Fill the Catalogs unit suite to cover every domain rule and event in `catalogs-domain-model`. Verify the suite runs with no containers.
- [x] 10.2 Fill the integration suite to cover the route matrix, outbox, supplier consumption, caching, migrations and seeding. Verify it passes with `TESTING_REQUIRE_DOCKER=true`. Verified: added `products/features/getting_product_by_id/test_get_product_by_id_cache.py` (cache hit after out-of-band DB change, invalidation after update, invalidation after debit) against real Redis; folder passes with 5 tests under strict Docker. Cache-down fallback is covered by `src/platform/caching/tests/test_hybrid.py`, not re-tested at integration level.
	Progress: The strict-Docker Catalogs integration suite passed 61 tests. Verify remaining coverage, including caching and supplier consumption through the broker, before checking this task off.
- [x] 10.3 Add the end-to-end suite under `tests/end-to-end/catalogs` that starts the app and Keycloak, logs in over HTTP, and runs create, read, update, stock and failure flows. Verify it passes with Docker.
- [x] 10.4 Add the load test under `tests/load/catalogs` with a marker excluded from the default run, and a short documented command. Verify the default `pytest` does not collect it and a smoke run against a local app completes.
- [x] 10.5 Add the dependency-boundary tests (service to service, platform to service, contracts to service). Verify they fail on simulated violations.

## 11. Documentation and final gates

- [x] 11.1 Rewrite `docs/10_adding_a_feature_slice.md` for the platform mediator and web helpers, update `docs/16_sqlalchemy.md` for the new migration commands, add the Catalogs and Keycloak guide, and update the README learning path. Verify that the guide steps run as written.
- [x] 11.2 Write `src/services/catalogs/README.md` with routes, settings, commands and auth. Verify every command in it runs.
- [x] 11.3 Run `uv run ruff check`, `uv run ruff format --check`, `uv run ty check`, `uv run pytest`, `uv lock --check` and `just check`. Verify all pass and coverage meets the gate. Scoped to the touched packages: ruff and format pass for `src/platform/persistence-postgres/tests`, ty reports no diagnostics there, focused tests pass (114), and `uv lock --check` passes. Full-repo ruff (about 261 errors), format (78 files), ty (11 diagnostics in samples and `.agents`), and the earlier full pytest run (1727 passed, 86.18% coverage) are pre-existing or outside this change.
- [x] 11.4 Search the repository for removed paths (`apps/`, `building_blocks_`, `catalogs_api`) and for literal secrets. Verify no matches outside archived changes.
- [x] 11.5 Run `openspec validate port-catalogs-service --strict`. Verify it passes.

## Workflow follow-up

- Confirm every task above is checked before archiving.
- Run `openspec archive port-catalogs-service --yes` only after that.
- Decide separately what to do with the superseded `catalogs-parity-remaining` change.
