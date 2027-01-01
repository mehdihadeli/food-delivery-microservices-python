# Design

## Context

Catalogs product handlers subclass `CommandHandler` or `QueryHandler` from `platform_abstractions`. Their endpoints inject `CommandBus` or `QueryBus` through `platform_web.endpoints`. `platform_core.mediator` already wraps mediatr 1.3.2 with `Mediator`, `ScopedMediator`, and a package scanner. Each feature slice spreads one use case across several modules (`_request`, `_validator`, `_response`, `_endpoint`, and the use case itself).

The .NET reference at `c:\Users\PC\Desktop\food-delivery-microservices` uses one use-case file, one endpoint file per feature, a mediator object for dispatch, and an `Events/Domain` folder for domain events. This design mirrors that shape using mediatr's documented `@Mediator.handler` style.

## Goals / Non-Goals

**Goals**

- Request handlers are plain classes decorated with `@Mediator.handler`. They have no base class.
- The package scanner discovers request handlers by the annotation on `handle`'s second parameter.
- Endpoints send requests through `ScopedMediator`.
- Each command or query has one use-case module. Each feature has one endpoint module.
- Domain events sit under `features/<feature>/v1/events/domain/`.
- A layout test and a registration test keep these rules from regressing.

**Non-Goals**

- Changing messaging, the outbox, or `CommandBus` and `QueryBus` dispatch. Messaging keeps the bus contracts.
- Changing the event handler base or the event bus.
- Changing HTTP routes, status codes, response bodies, or OpenAPI output.
- Changing database schema or migrations.
- Moving integration events or contracts in `food_delivery_contracts`.
- Changing supplier event handlers. They are event handlers and are not request handlers.

## Decisions

### Decision: Handlers are decorated plain classes with no base

Each request handler is a concrete class decorated with `@Mediator.handler`. It defines `async def handle(self, request: <RequestClass>)`. The parameter is named `request` to match the .NET reference and the endpoint code, and the annotation is the real class, not a string.

The `CommandHandler` and `QueryHandler` ABCs are removed from `platform_abstractions`. This is a breaking change for any import of those names. Only Catalogs and the platform samples and tests use them. The search found no other consumers.

*Alternative considered:* keep the ABCs and add the decorator. Rejected because it keeps the base-class indirection the change exists to remove, and mediatr does not need a base.

### Decision: The scanner detects handlers by annotation

`register_handlers_from_package` walks the package and its submodules. It registers a class when all of these hold:

- the class is concrete (`inspect.isclass` and not `inspect.isabstract`)
- `handle` is a function
- the annotation on `handle`'s second parameter is a class that subclasses `Command` or `Query`

Other classes are skipped. That includes event handlers, whose `handle` takes a domain event.

The scanner calls `Mediator.register_handler(cls)` explicitly. Decorators run only on the first import of a module, so a reset followed by a second scan would otherwise leave the registry empty. Registering the same class again is a no-op. A different class for the same request type raises `ValueError`.

*Alternative considered:* rely only on the decorator's import-time registration. Rejected because `reset_mediator_registry` clears the registry, and cached modules do not re-run decorators.

*Alternative considered:* silent first-wins, as mediatr does. Rejected because a duplicate handler would be dropped without warning.

### Decision: Endpoints dispatch through `ScopedMediator`

`map_command_endpoint`, `map_command_endpoint_with_result`, and `map_query_endpoint` inject `FromDishka[ScopedMediator]` and call `mediator.send`. Catalogs endpoints inject the same type. `CommandBus` and `QueryBus` stay registered for messaging and the outbox. Both bus implementations dispatch through the same mediator.

*Alternative considered:* remove `CommandBus` and `QueryBus` entirely. Rejected because the messaging consumer and outbox depend on `CommandBus`.

### Decision: Module layout per feature slice

For each command or query under `features/<feature>/v1/`:

- `<use_case>.py` holds the request class, its validator (when it has one), and the `@Mediator.handler` handler class.
- `<use_case>_endpoint.py` holds the endpoint class, its HTTP request model, and its HTTP response model. Request and response models stay separate classes.

Domain events go under `features/<feature>/v1/events/domain/<event>.py`. Each `events` and `events/domain` folder is a package. Event handlers, such as `product_created_view_handler.py`, stay in `events/domain/` and are exempt from the request-handler rule.

Absorbed modules are deleted with `rm`. Renamed tracked modules use `git mv`.

### Decision: Domain event wire names are not persisted

`EventBase.event_type` resolves through `default_type_mapper`. The default name is `module.QualName`, so moving an event module changes that string. The risk does not apply to Catalogs, for two reasons:

- `ProductIntegrationEventMapper` maps three product events (`ProductCreated`, `ProductStockDebited`, `ProductStockReplenished`) to contract types in `food_delivery_contracts`. Only the mapped contract instances are published to the outbox and the broker, and their names come from `food_delivery_contracts`, which this change does not touch.
- Catalogs does not use `persistence-eventstore`, so no domain event name is stored.

The other moved events (`ProductMaxThresholdChanged`, `ProductCategoryChanged`, `ProductPriceChanged`, `ProductSupplierChanged`, `ProductRestockThresholdChanged`, `ProductUpdated`) are not mapped to contracts and stay in process. Their wire names are not persisted.

Tasks verify this before moving any event. If a moved event ever reaches the outbox or event store, its wire name must be pinned to the old value with `default_type_mapper.register(type, name=...)` before the move, and the decision recorded here.

### Decision: Catalogs declares `mediatr` explicitly

Catalogs handlers import `Mediator` directly, so `mediatr>=1.3.2` is declared in `src/services/catalogs/pyproject.toml`. The lock is refreshed with `uv lock`. `uv.lock` is not hand-edited.

## Risks / Trade-offs

- **Breaking removal of `CommandHandler` and `QueryHandler`** → Limited to Catalogs, platform samples, and tests. All imports are updated in the same change, and the architecture test and full suite verify that nothing else imports them.
- **Postponed annotations are read as strings and skipped silently** → Handler modules must not use `from __future__ import annotations`. The layout test fails on that import, and a registration test asserts that every product handler is registered.
- **Silent first-wins duplicates in mediatr** → The scanner raises `ValueError` on a conflicting class. The decorator path remains silent, so the registration test covers the full product set.
- **Circular imports after module merges** → Endpoints import the use case module, and the use case module does not import endpoints. The unit and integration test suites import every moved module.
- **Event module moves change in-process wire names** → Explained above. No persisted or broker name changes, and the verification step greps for any persisted use before each move.
- **Event handlers skipped by the scanner** → Intentional. The scanner's annotation check excludes them, and the supplier handlers keep their existing registration path.

## Migration Plan

1. Update platform core and abstractions. Remove the ABCs and rewrite the scanner. Update tests and samples.
2. Update the web endpoint helpers and their tests.
3. Verify the event wire-name assumption, then move event modules with `git mv`.
4. Merge each Catalogs slice into its use-case and endpoint modules. Switch handlers to `@Mediator.handler` and endpoints to `ScopedMediator`.
5. Update `configuration.py`, `PRODUCT_VALIDATORS`, model imports, and the integration event mapper imports.
6. Add `mediatr` to Catalogs and run `uv lock`.
7. Update Catalogs unit and integration tests. Add the layout test and the registration test.
8. Update the two docs guides.
9. Run focused tests, then the full gate.
10. Check off `tasks.md` and archive the change.

Rollback: revert the change's commits. The ABCs and bus endpoints are restored by reverting the platform edits, and the slice layout by reverting the Catalogs edits.

## Open Questions

None blocking. Task 4.1 verified the event wire-name assumption before any event module moves:

- `DefaultDomainEventPublisher` persists a domain event only through an event mapper, a notification mapper, `HaveNotificationEvent`, `HaveExternalEvent`, or an integration mapper.
- Catalogs passes only `ProductIntegrationEventMapper`, which maps three events to contract types. No Catalogs domain event implements `HaveExternalEvent` or `HaveNotificationEvent`.
- The six moved events therefore stay in process and are not persisted. No `default_type_mapper.register` pin is required.
