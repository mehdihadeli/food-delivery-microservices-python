# shared-contracts Specification

## Purpose

TBD - created by archiving change port-catalogs-service. Update Purpose after archive.

## Requirements

### Requirement: Shared contracts package
A workspace package `food-delivery-contracts` SHALL hold the integration events and constants shared by services. It SHALL depend only on `platform-core` (which provides the integration event base) and its libraries, and SHALL NOT depend on any service.

#### Scenario: Dependency direction
- **WHEN** the package dependencies are inspected
- **THEN** no service package appears

### Requirement: Integration event contracts
The package SHALL define the Catalogs, Customers and Identity events below, each carrying an event id and creation time.

| Event | Fields |
|---|---|
| `ProductCreatedV1`, `ProductUpdatedV1` | id, name, category id, category name, stock |
| `ProductStockDebitedV1` | product id, new stock, debited quantity |
| `ProductStockReplenishedV1` | product id, new stock, replenished quantity |
| `SupplierCreatedV1`, `SupplierUpdatedV1` | id, name |
| `SupplierDeletedV1` | id |

#### Scenario: Created event
- **WHEN** a `ProductCreatedV1` is built with all fields
- **THEN** it exposes each field and carries an event id and creation time

### Requirement: Customer event contracts
The package SHALL define these events, each carrying an event id and creation time.

| Event | Fields |
|---|---|
| `CustomerCreatedV1` | customer id |
| `CustomerUpdatedV1` | id, first name, last name, email, phone number, identity id, created at, optional birth date, nationality, address |
| `RestockSubscriptionCreatedV1` | customer id, optional email |

#### Scenario: Customer event
- **WHEN** a `CustomerUpdatedV1` is built without the optional fields
- **THEN** the optional fields are absent and the event is valid

### Requirement: Identity event contracts
The package SHALL define `UserRegisteredV1` (identity id, email, phone number, user name, first name, last name, roles, optional permissions) and `UserStateUpdatedV1` (user id, old state, new state). User state SHALL be `active` or `locked`.

#### Scenario: Identity event
- **WHEN** a `UserStateUpdatedV1` is built with state `locked`
- **THEN** it exposes the old and new state

### Requirement: Contracts validate on construction
Contracts SHALL reject invalid values on construction and on deserialization: ids and quantities of zero or less; negative stock (zero stock is valid, because available stock may reach zero); blank names; invalid or blank emails; empty identity ids.

#### Scenario: Invalid stock
- **WHEN** `ProductCreatedV1` is built with stock -1
- **THEN** construction fails with a validation error

#### Scenario: Zero stock
- **WHEN** `ProductStockDebitedV1` is built with new stock 0
- **THEN** the event is valid

### Requirement: Stable wire format
Each event SHALL serialize to a documented JSON shape and round-trip without loss. Message type names SHALL be stable and versioned (for example `catalogs.product-created.v1`).

#### Scenario: Round trip
- **WHEN** an event is serialized and deserialized
- **THEN** the result equals the original

### Requirement: Authorization constants
The package SHALL define the roles `admin` and `user`; the permissions `gateway`, `catalogs.read|write|full`, `orders.*`, `customers.*` and `users.*`; the matching scopes with `:` in place of `.`; and the policy names `admin`, `user`, `catalogs.read` and `catalogs.write`. Converting a permission to a scope and back SHALL return the original.

#### Scenario: Permission to scope
- **WHEN** `catalogs.write` is converted to a scope
- **THEN** the result is `catalogs:write`

### Requirement: Resource names
The package SHALL define the kebab-case names of databases, caches and APIs used by services, such as `pg-catalogsdb`, `redis-catalogs` and `catalogs`.

#### Scenario: Name format
- **WHEN** the Catalogs Postgres resource name is read
- **THEN** it is `pg-catalogsdb`
