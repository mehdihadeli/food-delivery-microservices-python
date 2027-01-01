# local-dev-infrastructure Specification

## Purpose

TBD - created by archiving change port-catalogs-service. Update Purpose after archive.

## Requirements

### Requirement: Identity and observability services
The infrastructure compose file SHALL also define PostgreSQL, Keycloak, an OpenTelemetry collector, Jaeger, Zipkin, Prometheus, Grafana, Tempo and Loki, each wired from the existing config files, with ports bound to `127.0.0.1` and health checks where the image supports them.

#### Scenario: Traces reach a backend
- **WHEN** a service exports a span to the collector
- **THEN** the span is visible in Jaeger

### Requirement: Per-service databases
PostgreSQL SHALL create one database per service on first start, including `catalogs`.

#### Scenario: Catalogs database
- **WHEN** PostgreSQL starts with an empty volume
- **THEN** the `catalogs` database exists

### Requirement: Services are optional profiles
Observability services SHALL be in a compose profile so the default start brings up only what Catalogs needs (PostgreSQL, RabbitMQ, Redis, Keycloak).

#### Scenario: Default start
- **WHEN** the infrastructure recipe runs with no profile
- **THEN** the observability containers do not start
