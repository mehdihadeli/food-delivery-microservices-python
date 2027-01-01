# catalogs-authorization Specification

## Purpose

TBD - created by archiving change port-catalogs-service. Update Purpose after archive.

## Requirements

### Requirement: Tokens are validated against Keycloak
Catalogs SHALL accept only bearer tokens signed by the configured Keycloak realm, with the configured issuer, the audience `catalogs-microservice-client`, and an unexpired lifetime. Roles SHALL be read from realm and client role claims.

#### Scenario: Wrong audience
- **WHEN** a token for another audience is sent
- **THEN** the response is 401 problem details

#### Scenario: Expired token
- **WHEN** a token past its expiry is sent
- **THEN** the response is 401 problem details

### Requirement: Read and write roles
Read routes SHALL require the client role `catalogs:read`, `catalogs:read-write` or the realm role `admin`. Write routes SHALL require `catalogs:write`, `catalogs:read-write` or `admin`. A request with no token SHALL respond 401. A valid token without the required role SHALL respond 403. Both SHALL be problem details.

#### Scenario: Reader writes
- **WHEN** a token with only `catalogs:read` posts to a write route
- **THEN** the response is 403 problem details

#### Scenario: Admin
- **WHEN** a token with the `admin` realm role calls any Catalogs route
- **THEN** the request is authorized

### Requirement: Health endpoints are anonymous
`/health` and `/alive` SHALL NOT require a token.

#### Scenario: Probe
- **WHEN** an unauthenticated client requests `/alive`
- **THEN** the response is 200

### Requirement: Tokens are never logged
Catalogs SHALL NOT write bearer tokens or client secrets to logs or error responses.

#### Scenario: Rejected token
- **WHEN** an invalid token is rejected
- **THEN** no log line or response body contains the token
