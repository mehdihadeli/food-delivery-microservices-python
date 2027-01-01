# keycloak-deployment Specification

## Purpose

TBD - created by archiving change port-catalogs-service. Update Purpose after archive.

## Requirements

### Requirement: Keycloak in local infrastructure
The local infrastructure stack SHALL include a Keycloak service, started by the infrastructure recipe, that imports the `food-delivery-microservices` realm on first start. Its port SHALL bind to `127.0.0.1`. Its health check SHALL use the management health endpoint.

#### Scenario: Realm available
- **WHEN** the stack is healthy
- **THEN** the realm discovery document is served at `/realms/food-delivery-microservices/.well-known/openid-configuration`

### Requirement: Realm secrets come from the environment
The realm file SHALL contain placeholders for every client secret and user password. The compose file SHALL pass their values from `.env` and SHALL NOT define defaults. No realm or compose file SHALL contain a literal secret.

#### Scenario: Missing secret
- **WHEN** a required secret variable is unset
- **THEN** compose fails and names the variable

### Requirement: Realm content
The realm SHALL define the realm roles `admin`, `restaurant_owner`, `delivery_driver` and `customer`, and a confidential client per service plus test clients for password and client-credentials flows.

#### Scenario: Realm roles
- **WHEN** the realm is imported
- **THEN** the four realm roles and the per-service clients exist

### Requirement: Service client roles and users
The realm SHALL define the client roles `<service>:read`, `<service>:write` and composite `<service>:read-write` for catalogs, customers, users and orders, and the users `app-admin` (admin, read and write on all services) and `app-user` (customer, read on all services). Tokens issued for any realm client SHALL include the audience `catalogs-microservice-client` for users holding Catalogs roles and the role claims Catalogs reads.

#### Scenario: Admin token
- **WHEN** `app-admin` obtains a token for the Catalogs client
- **THEN** the token carries the audience `catalogs-microservice-client`, the `admin` realm role and `catalogs:read` and `catalogs:write`

### Requirement: Import is idempotent
Restarting Keycloak with an existing data volume SHALL NOT fail or duplicate the realm.

#### Scenario: Restart
- **WHEN** the stack is stopped and started without removing volumes
- **THEN** the realm and its users are unchanged

### Requirement: Keycloak telemetry
Keycloak SHALL export traces and metrics to the OpenTelemetry collector.

#### Scenario: Metrics
- **WHEN** Keycloak is running
- **THEN** its metrics endpoint responds on the management port
