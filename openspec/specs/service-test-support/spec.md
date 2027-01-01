# service-test-support Specification

## Purpose

TBD - created by archiving change port-catalogs-service. Update Purpose after archive.

## Requirements

### Requirement: Shared test library capabilities
The shared test library SHALL provide: real PostgreSQL, Redis, RabbitMQ and Keycloak containers on demand; per-test data reset; fake and real token issuance (admin and normal user); an authenticated HTTP client per role; helpers to wait for a condition and to assert problem-details responses; correlation-id propagation on test clients; and hooks to start and stop background workers manually.

#### Scenario: Container unavailable
- **WHEN** a requested container cannot start and strict mode is off
- **THEN** dependent tests are skipped with a reason

#### Scenario: Strict mode
- **WHEN** strict mode is on and a container cannot start
- **THEN** dependent tests fail

### Requirement: Real Keycloak login in tests
The Keycloak test fixture SHALL import the project realm and provide helpers that obtain a token through the password grant and the client-credentials grant.

#### Scenario: Admin login
- **WHEN** a test logs in as `app-admin`
- **THEN** it receives a token that Catalogs accepts for write routes

### Requirement: Fakers
A `catalogs-testkit` package SHALL provide valid, unique-id fakers for brand, category, supplier and product, using the same value ranges as the reference (stock 10 to 20 with restock 5 and maximum 20; dimensions 10 to 50; size one of S, M, L; price one of 100, 200, 500).

#### Scenario: Valid and unique
- **WHEN** five products are generated
- **THEN** each passes domain validation and ids are unique

### Requirement: Test layers
Catalogs SHALL have separate suites: unit (no I/O), integration (real containers, application in process), dependency resolution (the container resolves every registered type), end-to-end (running application over HTTP with real Keycloak), and load (opt-in, never in the default run).

#### Scenario: Default run
- **WHEN** the default test command runs
- **THEN** the unit suite runs and containers-dependent suites run or skip, and load tests do not run

### Requirement: Behavior coverage
Tests SHALL cover each domain rule and event, each product route (success, validation 422, not found 404, conflict 409, unauthorized 401, forbidden 403), outbox commit and rollback, supplier event consumption, cache hit, miss, invalidation and failure, migrations up and down, and the seed command.

#### Scenario: Route matrix
- **WHEN** the integration suite runs
- **THEN** every route has at least one success and one failure test

### Requirement: Dependency boundaries
A test SHALL fail if a service imports another service, if a platform package imports a service, or if the shared contracts import a service.

#### Scenario: Forbidden import
- **WHEN** Catalogs imports a Customers module
- **THEN** the boundary test fails
