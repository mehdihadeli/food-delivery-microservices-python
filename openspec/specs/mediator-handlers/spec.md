# mediator-handlers Specification

## Purpose

Defines how request handlers are declared, discovered, registered with mediatr, and dispatched through the request-scoped mediator so that every service slice uses one handler shape and one dispatch path.

## Requirements

### Requirement: Request handlers are plain decorated classes

A request handler SHALL be a concrete class with an `async handle` method that takes the request as its second parameter (after `self`) and is annotated with the real request class. The class SHALL be registered with mediatr through the `@Mediator.handler` decorator. A request handler SHALL NOT subclass the removed `CommandHandler` or `QueryHandler` base classes.

#### Scenario: Handler is declared with the decorator

- **WHEN** a developer declares a handler for a command or query
- **THEN** the class is decorated with `@Mediator.handler`, defines `async def handle(self, request: <Request>)`, and uses the concrete request class (not a string annotation) for `request`

#### Scenario: Handler does not use a removed base class

- **WHEN** a handler module is imported
- **THEN** the platform no longer exposes `CommandHandler` or `QueryHandler`, and handlers do not inherit from any request-handler base class

### Requirement: Package scanning registers handlers by annotation

`register_handlers_from_package` SHALL register each concrete class in the package and its submodules whose `handle` method takes a second parameter annotated with a subclass of `Command` or `Query`. Other classes, including domain event handlers, SHALL be skipped.

#### Scenario: Command and query handlers are registered

- **WHEN** a package contains a command handler and a query handler annotated with their request classes
- **THEN** after scanning, mediatr dispatches each request type to its handler

#### Scenario: Event handlers are not registered as request handlers

- **WHEN** a package contains a class whose `handle` takes a domain event
- **THEN** scanning does not register that class as a request handler

#### Scenario: Abstract classes are skipped

- **WHEN** a package contains an abstract class whose `handle` takes a command
- **THEN** scanning does not register that class

### Requirement: Package scanning is repeatable and rejects conflicts

Scanning the same package again SHALL leave the registry unchanged. Scanning SHALL raise `ValueError` when a different handler class is already registered for the same request type.

#### Scenario: Scanning is repeatable after a reset

- **WHEN** the registry is reset and the same package is scanned again
- **THEN** each request type resolves to the same handler class as before the reset

#### Scenario: Conflicting handler is rejected

- **WHEN** two different handler classes declare the same request type
- **THEN** scanning raises `ValueError` naming both classes

### Requirement: Endpoints dispatch through the request-scoped mediator

Web endpoint helpers that accept a command or query SHALL resolve `ScopedMediator` from the request scope and send the request through it. Endpoint code in a service SHALL inject `ScopedMediator` to send requests. `CommandBus` and `QueryBus` SHALL remain available for messaging and the transactional outbox, and SHALL continue to dispatch through the same mediator.

#### Scenario: Command endpoint sends through the mediator

- **WHEN** a command endpoint receives a valid request
- **THEN** the endpoint sends the command through the request-scoped `ScopedMediator` and returns the response defined by the endpoint

#### Scenario: Query endpoint sends through the mediator

- **WHEN** a query endpoint receives valid query parameters
- **THEN** the endpoint sends the query through the request-scoped `ScopedMediator` and returns the mapped result

#### Scenario: Messaging keeps the command bus

- **WHEN** the messaging consumer or outbox sends an internal command
- **THEN** it continues to use `CommandBus`, which dispatches through the same mediator
