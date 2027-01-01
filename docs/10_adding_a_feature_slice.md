# Adding a feature slice

This walkthrough adds a new use case to `catalogs` following the existing
slices. Use `creating_product` as the reference (command, handler, validator,
endpoint, and tests). Requests are dispatched through the platform mediator in
`platform_core.mediator`, and HTTP wiring uses helpers from `platform_web`.

## 1. Create the folder

Slices live under the products module, not at the service root:

```text
src/services/catalogs/src/catalogs/products/features/<feature_name>/v1/
├── <use_case>.py            # one command or query, its validator, and its @Mediator.handler class
├── <use_case>_endpoint.py   # one MinimalEndpoint module for the feature's route
└── events/
    └── domain/              # domain event and event handler modules for this feature
```

Each version folder holds at most one use-case module. Request and response
models live in the endpoint module, and the command, validator, and handler live
in the use-case module. Domain events and their handlers always go under
`events/domain/`. Use `snake_case` verb folders such as `archiving_product`.
Tests mirror this layout under `src/services/catalogs/tests/integration/products/features/`.

## 2. Write the command or query and its handler

Copy the shape of
[create_product.py](../src/services/catalogs/src/catalogs/products/features/creating_product/v1/create_product.py):

- A frozen dataclass that extends `Command[T]` (writes) or `Query[T]` (reads) from
  `platform_abstractions`. Add `TxRequest` for write transactions.
- A handler class decorated with `@Mediator.handler` (from `mediatr`). It has an async
  `handle(self, request: <Command>)` method, and the annotation on `request` is what
  mediatr uses to discover the request type. Do not add `from __future__ import annotations`
  to this module, because it turns the annotation into a string that discovery cannot read.
  Dependencies (session, id generator, checkers) are constructor-injected by the container.

Handlers raise domain exceptions, never HTTP errors. The problem-details handler
maps them to responses. Do not import FastAPI in a handler.

## 3. Register the handler

Handlers are discovered, not listed by hand:

- Add the `@Mediator.handler` decorator to the handler class. The decorator registers
  the class with mediatr.
- Add a `provide(<Handler>, scope=Scope.REQUEST)` line to `ProductsProvider` in
  [products/configuration.py](../src/services/catalogs/src/catalogs/products/configuration.py).
  The container needs it to build the handler's dependencies.
- `register_product_handlers` calls `register_handlers_from_package(products)`, which
  scans every submodule of `catalogs.products` and registers each concrete class whose
  `handle` takes a `Command` or `Query`. Event handlers are skipped. The scanner raises
  `ValueError` when two different handlers claim the same request type.
  See [platform_core/mediator.py](../src/platform/core/src/platform_core/mediator.py).
- Event handlers are registered separately on `EventHandlerRegistry`, as
  `ProductCreatedViewHandler` is in `register_product_handlers`.

The `@Mediator.handler` decorator and the package scan register the same class. Because
mediatr keeps the first registration silently, the scanner rejects any conflict instead of
letting one handler shadow another.

## 4. Add input validation (optional)

If the command has rules beyond field types, subclass `RuleValidator[<Command>]`
from `platform_validation`, as in
[create_product_validator.py](../src/services/catalogs/src/catalogs/products/features/creating_product/v1/create_product_validator.py),
and add it to `PRODUCT_VALIDATORS` in the same configuration module.

## 5. Expose the endpoint

Write a `MinimalEndpoint` subclass with `group_name` and `map_endpoint(self, router)` in
the feature's `<use_case>_endpoint.py`. Keep request and response models in that module too.

- Read routes depend on `CATALOGS_READ` and inject `mediator: FromDishka[ScopedMediator]`
  from `platform_core.mediator`, then call `await mediator.send(<Query>(...))`, as in
  [get_product_by_id_endpoint.py](../src/services/catalogs/src/catalogs/products/features/getting_product_by_id/v1/get_product_by_id_endpoint.py).
- Write routes use `map_command_endpoint_with_result` from `platform_web` on a
  sub-router that carries `CATALOGS_WRITE`, as in
  [create_product_endpoint.py](../src/services/catalogs/src/catalogs/products/features/creating_product/v1/create_product_endpoint.py).
  Map the request model to a command in a `to_command` function. The helper sends the
  command through the injected `ScopedMediator`, so the endpoint does not receive a bus.
- Endpoints never import handlers or buses. They depend only on the command or query type.

Document every response with `problem_responses({...})`.

Endpoints are discovered by `map_products_module_endpoints(app)` in
[products/configuration.py](../src/services/catalogs/src/catalogs/products/configuration.py),
which `map_application_endpoints(app)` calls. No router is added to
[app.py](../src/services/catalogs/src/catalogs/app.py) by hand.

## 6. Keep HTTP and domain concerns apart

- Endpoints validate the request model, build the command, send it, and shape the response.
- Handlers apply domain rules and persistence through the injected `AsyncSession`.
- Authorization attaches `CATALOGS_READ` or `CATALOGS_WRITE`. Role names live in
  [authorization.py](../src/services/catalogs/src/catalogs/shared/extensions/host_application_builder/authorization.py).

## 7. Add tests

- Handler tests in `tests/integration/...` use the real database fixtures.
- Endpoint tests cover success, validation failures, reader and writer authorization,
  and each documented domain error.
- Name every test `should_<expected_behavior>_when_<condition>` and use Shouldly assertions.
- Cover every branch the handler adds, because the coverage gate is branch-based.

Run focused tests with `uv run pytest <path> --no-cov -q -p no:cacheprovider`.
Set `TESTING_REQUIRE_DOCKER=true` so Testcontainers-backed tests fail instead of skipping.

## 8. Migrate only when the schema changes

If the slice adds or changes a table, follow [16_sqlalchemy.md](16_sqlalchemy.md) to
create an Alembic revision and test it against PostgreSQL.

## 9. Check the change

```bash
uv run ruff check . && uv run ruff format --check .
uv run ty check
uv run pytest
```

Or run the whole gate with `just check`.
