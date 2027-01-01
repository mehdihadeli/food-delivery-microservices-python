# Proposal

## Why

Request handlers still subclass the platform `CommandHandler` and `QueryHandler` ABCs, and the web endpoint helpers inject `CommandBus` and `QueryBus`. Each Catalogs feature also splits one use case across three to five modules (`_request`, `_response`, `_validator`, `_endpoint`, and the use case itself). The .NET reference keeps one use-case file and one endpoint file per feature and dispatches through the mediator object. Aligning the Python layout with mediatr's documented `@Mediator.handler` style removes the base-class indirection and makes each feature easier to read in one place.

## What Changes

- Remove the `CommandHandler` and `QueryHandler` ABCs. Request handlers become plain classes decorated with `@Mediator.handler`, with an async `handle(self, request: <Request>)` method whose second parameter is annotated with the real request class. **BREAKING** for any code importing `CommandHandler` or `QueryHandler` from `platform_abstractions`.
- `register_handlers_from_package` SHALL register concrete classes whose `handle` request annotation is a `Command` or `Query` subclass, instead of checking for the removed ABCs. Event handlers are skipped because their `handle` takes a domain event.
- The web endpoint helpers (`map_command_endpoint`, `map_command_endpoint_with_result`, `map_query_endpoint`) inject `ScopedMediator` and send requests through it. `CommandBus` and `QueryBus` stay for messaging and the outbox.
- Each Catalogs feature slice (creating, debiting, getting by id, getting products view, listing, replenishing, updating) merges its command or query, validator, and handler into one use-case module. Its request and response models move into the endpoint module.
- Endpoints in Catalogs inject `FromDishka[ScopedMediator]` instead of `CommandBus` or `QueryBus`.
- Domain events in Catalogs move into `v1/events/domain/` in each slice that owns them, mirroring the .NET `Events/Domain` folder. Import sites are updated.
- Catalogs declares `mediatr` as an explicit dependency because its handlers import the `Mediator` decorator directly.
- Update platform tests and samples to the new handler shape, the feature slice guide, and the platform packages guide.

## Capabilities

### New Capabilities

- `mediator-handlers`: how request handlers are declared, discovered, registered, and dispatched through the request-scoped mediator, including which bus contracts remain.
- `catalogs-feature-layout`: the module layout of Catalogs product feature slices and where their domain events live.

### Modified Capabilities

- None. HTTP routes, status codes, and response bodies are unchanged; `catalogs-products-api` keeps its requirements.

## Impact

- Platform: `src/platform/abstractions` (ABC removal), `src/platform/core` (scanner and mediator module), `src/platform/web` (endpoint helpers), `src/platform/samples`, and tests in core, caching, persistence-mongo, persistence-postgres, and validation.
- Catalogs: seven feature slices, `models/product.py`, `integration_event_mapper.py`, `configuration.py`, and the unit and integration tests that import moved modules.
- Dependencies: `mediatr` added to `src/services/catalogs/pyproject.toml`; `uv.lock` refreshed with `uv lock`.
- Docs: `docs/10_adding_a_feature_slice.md` and `docs/24_platform_packages.md`.
