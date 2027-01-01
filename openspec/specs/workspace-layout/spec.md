# workspace-layout Specification

## Purpose

TBD - created by archiving change port-catalogs-service. Update Purpose after archive.

## Requirements

### Requirement: Workspace resolves
Every workspace member and workspace source in the root `pyproject.toml` SHALL exist on disk. `uv lock --check` SHALL succeed. Platform packages SHALL be workspace members under `src/platform/*` (excluding samples), services SHALL be listed explicitly, and the shared contracts and test kit SHALL be members.

#### Scenario: Lock check
- **WHEN** `uv lock --check` runs
- **THEN** it exits zero

### Requirement: Tool configuration matches the layout
Ruff source roots, first-party modules and coverage sources SHALL list only existing modules and SHALL include Catalogs, the shared contracts and the test kit.

#### Scenario: Lint
- **WHEN** the lint recipe runs
- **THEN** it reports no unresolved first-party imports

### Requirement: Service-targeted tasks
The task runner SHALL run, migrate, seed and containerize a named service, and SHALL provide infrastructure start, stop and log recipes. No recipe SHALL remove volumes.

#### Scenario: Run Catalogs
- **WHEN** the run recipe is called with `catalogs`
- **THEN** the Catalogs API starts

### Requirement: Container image per service
A single Dockerfile SHALL build any workspace service from a build argument, run as a non-root user, and use the health endpoint for its health check.

#### Scenario: Build Catalogs
- **WHEN** the image is built with the service argument `catalogs`
- **THEN** it starts the Catalogs API and `/alive` responds

### Requirement: Documentation matches
The README learning path and the developer guides SHALL describe the current layout, mediator and web helpers, test kit, Keycloak setup and task runner entries.

#### Scenario: Stale references
- **WHEN** the docs are searched for removed paths such as `apps/` or `building_blocks_`
- **THEN** no matches remain
