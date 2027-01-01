# Tasks

Run tasks in order. Check each box when its verification passes. Focused tests use `uv run pytest <path> --no-cov -q -p no:cacheprovider`.

## 1. Platform core and abstractions

- [x] 1.1 Rewrite `register_handlers_from_package` in `src/platform/core/src/platform_core/mediator.py` to detect handlers by the annotation on `handle`'s second parameter. Skip abstract classes and classes whose request is not a `Command` or `Query`. Call `Mediator.register_handler` explicitly. Raise `ValueError` when a different class is already registered for the same request type. Verify: scanner tests in task 3.1 pass.
- [x] 1.2 Remove `CommandHandler` from `src/platform/abstractions/src/platform_abstractions/commands.py` and `QueryHandler` from `queries.py`. Drop unused `ABC` and `abstractmethod` imports in `queries.py`. Keep `Command`, `TxRequest`, `InternalCommand`, `CommandBus`, `InternalCommandMapper`, `Query`, and `QueryBus`. Verify: `grep -rn "CommandHandler\|QueryHandler" src/platform` shows no matches outside docs and tests being updated.
- [x] 1.3 Remove the two ABCs from any package `__init__.py` re-exports. Verify: `uv run python -c "import platform_abstractions, platform_core"` succeeds.

## 2. Platform web endpoints

- [x] 2.1 Change `map_command_endpoint`, `map_command_endpoint_with_result`, and `map_query_endpoint` in `src/platform/web/src/platform_web/endpoints.py` to inject `mediator: FromDishka[ScopedMediator]` and call `await mediator.send(...)`. Update imports, docstrings, and type hints. Verify: focused web tests in task 2.2 pass.
- [x] 2.2 Update `src/platform/web/tests/test_endpoints.py` fakes to use `ScopedMediator` instead of `CommandBus` and `QueryBus`. Verify: `uv run pytest src/platform/web --no-cov -q -p no:cacheprovider` passes.

## 3. Platform tests and samples

- [x] 3.1 Rewrite scanner tests in `src/platform/core/tests/test_mediator.py` for annotation detection, abstract skipping, event handler skipping, repeatable scan after reset, and conflict `ValueError`. Name each test `should_*`. Verify: the discovered count includes the new tests (`--collect-only -q`).
- [x] 3.2 Update `src/platform/core/tests/test_di.py` to remove ABC references. Bus assertions stay. Verify: focused core tests pass.
- [x] 3.3 Update `src/platform/persistence-mongo/tests/test_transaction_behavior.py` and `src/platform/persistence-postgres/tests/test_transaction_behavior.py` to use plain handlers. Handlers stay undecorated and are registered explicitly with `register_handlers(...)` in each test, because the autouse `reset_mediator_registry` fixture clears decorator registrations. Verify: both focused persistence test runs pass (8 passed).
- [x] 3.4 Update `src/platform/samples/core/eshop/commands.py`. Check `demo.py` and `main.py` in the same folder for ABC references. Verify: `uv run python -m compileall src/platform/samples/core` succeeds and grep shows no ABC references. Done: `PlaceOrderHandler` has no base; `uv run python src/platform/samples/core/main.py demo` printed `confirmation=ORD-60091`; grep for ABC and handler-base names in `samples/core` is empty.
- [x] 3.5 Grep `src/platform` for `CommandHandler` and `QueryHandler`. Verify: no matches.

## 4. Catalogs event wire names

- [x] 4.1 Before moving any event module, confirm that no moved domain event reaches the outbox, the broker, or `persistence-eventstore`. Grep `src/services/catalogs/src` for `persistence-eventstore` and `EventStore` usage, and confirm `ProductIntegrationEventMapper` publishes only contract types. If a moved event could be persisted, pin its old wire name with `default_type_mapper.register(type, name=...)` before the move and record the decision in `design.md`. Verify: the check result is written to `design.md` or confirmed in the task notes. Done: recorded in `design.md` Open Questions. Six moved events are not persisted; no pin needed.

## 5. Catalogs merges and handler decorators

- [x] 5.1 Merge `creating_product/v1/create_product_validator.py` into `create_product.py` and delete the validator file with `rm`. Move `create_product_request.py` and `create_product_response.py` into `create_product_endpoint.py` and delete the absorbed files with `rm`. Verify: the use-case module exports the command, validator, and handler.
- [x] 5.2 Merge `debiting_product_stock/v1/debit_product_stock_request.py` into `debit_product_stock_endpoint.py` and delete the absorbed file. Verify: endpoint module imports resolve.
- [x] 5.3 Merge `getting_product_by_id/v1/get_product_by_id_response.py` into `get_product_by_id_endpoint.py` and delete the absorbed file. Verify: endpoint module imports resolve.
- [x] 5.4 Merge `getting_products_view/v1/get_products_view_response.py` into `get_products_view_endpoint.py` and delete the absorbed file. Verify: endpoint module imports resolve.
- [x] 5.5 Merge `listing_products/v1/list_products_request.py` and `list_products_response.py` into `list_products_endpoint.py` and delete the absorbed files. Verify: endpoint module imports resolve.
- [x] 5.6 Merge `replenishing_product_stock/v1/replenish_product_stock_request.py` into `replenish_product_stock_endpoint.py` and delete the absorbed file. Keep the `__init__.py` empty. Verify: endpoint module imports resolve.
- [x] 5.7 Merge `updating_product/v1/update_product_request.py` into `update_product.py` and delete the absorbed file. Keep `to_command` in `update_product_endpoint.py`. Verify: endpoint module imports resolve.
- [x] 5.8 Convert the seven handlers to `@Mediator.handler` classes with no base. Rename the parameter from `command` or `query` to `request`. Remove `CommandHandler` and `QueryHandler` imports. Verify: `grep -rn "CommandHandler\|QueryHandler" src/services/catalogs` shows no matches.
- [x] 5.9 Update `src/services/catalogs/src/catalogs/products/configuration.py` for the new module paths and `PRODUCT_VALIDATORS`. Keep `register_product_handlers` and the `ProductCreatedViewHandler` registration. Verify: the application imports (`uv run python -c "import catalogs.products.configuration"`).

## 6. Catalogs event moves

- [x] 6.1 Move six event modules into `events/domain/` with `git mv`: `changing_max_threshold/v1/product_max_threshold_changed.py`, `changing_product_category/v1/events/product_category_changed.py`, `changing_product_price/v1/product_price_changed.py`, `changing_product_supplier/v1/events/product_supplier_changed.py`, `changing_restock_threshold/v1/product_restock_threshold_changed.py`, and `updating_product/v1/product_updated.py`. Add `__init__.py` to each `events` and `events/domain` folder that lacks one. Verify: every moved module exists at its new path.
- [x] 6.2 Grep the old module paths and update every importer: `models/product.py`, `integration_event_mapper.py`, unit tests, and integration tests. Verify: grep for each old module path shows no matches.

## 7. Catalogs endpoints and dependencies

- [x] 7.1 Change every Catalogs product endpoint to inject `FromDishka[ScopedMediator]` instead of `CommandBus` or `QueryBus`. Verify: grep shows no `CommandBus` or `QueryBus` in Catalogs endpoint modules.
- [x] 7.2 Add `mediatr>=1.3.2` to `src/services/catalogs/pyproject.toml` and run `uv lock`. Do not hand-edit `uv.lock`. Verify: `uv lock --check` passes.

## 8. Catalogs tests

- [x] 8.1 Update unit tests: `tests/unit/products/features/creating_product/test_create_product.py`, `tests/unit/products/features/getting_product_by_id/test_get_product_by_id.py`, `test_get_product_by_id_caching.py`, `tests/unit/products/test_integration_event_mapper.py`, and `tests/unit/test_composition.py`. Verify: focused unit tests pass.
- [x] 8.2 Update integration tests: `tests/integration/dependency/test_dependencies.py` (bus assertions stay where messaging uses them), `tests/integration/products/features/*` endpoint tests, and `tests/integration/suppliers/test_supplier_events.py`. Verify: focused integration tests pass.
- [x] 8.3 Add a `should_*` layout test. It parses each feature version folder with `ast`. It fails when a request, response, validator, or request-handler module exists directly under a version folder, when a domain event module sits outside `events/domain`, or when a feature module contains `from __future__ import annotations`. Verify: the test passes on the tree and fails on a planted split module (then removed).
- [x] 8.4 Add a `should_*` test that every product request handler is registered after `register_product_handlers`. Verify: the test passes and its discovered count is recorded. Recorded: 7 product request handlers discovered; `test_product_handler_registration.py` passes (2 tests); the layout test passes on the tree and fails on a planted `*_request.py` (plant removed). Note: `test_app.py` 503s in the full integration run were RabbitMQ testcontainer startup flakes; focused reruns passed (3/3).

## 9. Docs

- [x] 9.1 Update `docs/10_adding_a_feature_slice.md` to describe the decorated handler, the use-case module, the endpoint module, the `events/domain` folder, and `ScopedMediator` injection. Replace `CommandBus` references with the mediator approach where endpoints are concerned.
- [x] 9.2 Update `docs/24_platform_packages.md` for the removed ABCs, the scanner behavior, and endpoint injection.

## 10. Verification

- [x] 10.1 Run focused tests for `src/platform/core`, `src/platform/web`, `src/platform/caching`, `src/platform/validation`, `src/platform/persistence-mongo`, and `src/platform/persistence-postgres`. Verify: all pass, and the discovered counts are recorded. Recorded: 555 passed.
- [x] 10.2 Run Catalogs unit and integration tests and `tests/architecture`. Verify: all pass. Recorded: 261 passed (197 unit and architecture, 64 integration).
- [x] 10.3 Run lint, type check, and tests scoped to the packages touched by this change. Verify: all pass and the discovered count matches. Recorded: Ruff check and format, `ty check`, `tombi lint` on `src/services/catalogs/pyproject.toml`, and `uv lock --check` pass on `src/platform/{core,abstractions,web,persistence-mongo,persistence-postgres,caching,validation,samples/core}`, `src/services/catalogs`, and `tests/architecture`. Tests: 555 platform plus 261 Catalogs and architecture. Scope exclusion: repo-wide `just lint`, `just type-check`, and `just test` are not run as gates because they fail on pre-existing code outside this change. Lint fails on `src/platform/messaging/tests/test_integration.py:87` (staged in the index before this change) and on `.agents/skills/**` scripts. `ty` fails on `.agents/**` and `src/platform/samples/{ai-agent-framework,ai-langgraph,ai-pydantic-ai,opentelemetry,vectordb}`. Follow-up owned separately.
- [x] 10.4 Run `openspec validate mediatr-feature-slice-layout`. Verify: valid. Recorded: valid.

## 11. Close-out

- [x] 11.1 Confirm every box in this file is checked, or record the reason on the unchecked item. Recorded: all boxes checked; 10.3 carries its scope exclusion.
- [x] 11.2 Run `openspec archive mediatr-feature-slice-layout` and confirm no completed change remains in `openspec/changes/`. Recorded: archived; `openspec/changes/` has no remaining mediatr change.

## Workflow follow-up

- Archive only after task 10 passes.
- Leave the unrelated dirty git index untouched. Do not restage, commit, or revert unrelated files.
