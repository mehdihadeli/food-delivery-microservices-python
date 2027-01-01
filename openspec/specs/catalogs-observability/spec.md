# catalogs-observability Specification

## Purpose

TBD - created by archiving change port-catalogs-service. Update Purpose after archive.

## Requirements

### Requirement: Readiness and liveness
Catalogs SHALL serve `/alive` (process is up) and `/health` (PostgreSQL, RabbitMQ and Redis reachable). `/health` SHALL respond 503 when a dependency is unreachable.

#### Scenario: Database down
- **WHEN** PostgreSQL is unreachable
- **THEN** `/health` responds 503 and `/alive` responds 200

### Requirement: Telemetry export
When an OTLP endpoint is configured, Catalogs SHALL export traces, metrics and logs with service name `catalogs`. Traces SHALL cover HTTP requests, database calls and message publishing, and SHALL carry the correlation id. Health endpoints SHALL be excluded from traces.

#### Scenario: Request trace
- **WHEN** a request is served with an OTLP endpoint set
- **THEN** a span for the request and its database calls reaches the collector

### Requirement: Correlation id propagation
A request without `X-Correlation-ID` SHALL get one, and the same value SHALL be returned in the response and carried on published messages.

#### Scenario: Missing header
- **WHEN** a request has no correlation header
- **THEN** the response includes a generated `X-Correlation-ID`
