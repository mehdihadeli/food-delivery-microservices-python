# catalogs-feature-layout Specification

## Purpose

Defines the module layout of Catalogs product feature slices so that each use case is readable in one place, its endpoint and transport models sit together, and domain events are grouped the same way as the .NET reference (`Events/Domain`).

## Requirements

### Requirement: Use case module holds the request, validator, and handler

Each command or query slice under `features/<feature>/v1/` SHALL place its request (command or query) class, its validator (when it has one), and its handler in a single use-case module named after the use case. The module SHALL NOT be split into separate request or validator modules. A request handler SHALL NOT live in a separate module; event handlers are not request handlers and follow the events requirement.

#### Scenario: Command slice keeps request, validator, and handler together

- **WHEN** a developer opens the use-case module for a command such as creating a product
- **THEN** the command class, its validator, and its `@Mediator.handler` handler class are all defined in that module

#### Scenario: No separate request or validator modules

- **WHEN** the Catalogs products feature tree is listed
- **THEN** no `*_request.py`, `*_validator.py`, or request-handler `*_handler.py` module exists directly under a feature version folder; event handlers in `events/domain/` are exempt

### Requirement: Endpoint module holds the endpoint, request model, and response model

Each feature version folder SHALL place its endpoint class together with the HTTP request model and response model in a single endpoint module named `<use_case>_endpoint.py`. Request and response models SHALL remain separate classes, following the HTTP contract rules already defined for Catalogs.

#### Scenario: Endpoint module contains the transport models

- **WHEN** a developer opens the endpoint module for a feature
- **THEN** the endpoint class, its request model, and its response model are defined in that module

#### Scenario: No separate request or response modules

- **WHEN** the Catalogs products feature tree is listed
- **THEN** no `*_request.py` or `*_response.py` module exists under a feature version folder

### Requirement: Domain events live under the events domain folder

Every domain event owned by a Catalogs product feature SHALL be defined under `features/<feature>/v1/events/domain/`, including events from slices that only emit the event. Each `events` and `events/domain` folder SHALL be a package.

#### Scenario: Event-only slice keeps its event under events domain

- **WHEN** a feature slice contains only a domain event, such as a price change
- **THEN** the event module is located at `features/<feature>/v1/events/domain/<event>.py`

#### Scenario: Event modules are importable from their new path

- **WHEN** product domain code or the integration event mapper imports a domain event
- **THEN** the import uses the `events.domain` path and resolves without an import error

### Requirement: Feature layout is enforced by tests

Catalogs SHALL include automated tests that fail when a feature version folder contains a separate request, response, validator, or request-handler module, or when a domain event module sits outside `events/domain`.

#### Scenario: Layout test passes on the conforming tree

- **WHEN** the layout test runs against the current Catalogs products tree
- **THEN** it passes

#### Scenario: Layout test fails on a split module

- **WHEN** a separate request or validator module is added under a feature version folder
- **THEN** the layout test fails and names the offending module
