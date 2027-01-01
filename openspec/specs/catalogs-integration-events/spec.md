# catalogs-integration-events Specification

## Purpose

TBD - created by archiving change port-catalogs-service. Update Purpose after archive.

## Requirements

### Requirement: Product events are published through the outbox
Catalogs SHALL publish `ProductCreatedV1`, `ProductUpdatedV1`, `ProductStockDebitedV1` and `ProductStockReplenishedV1` through a transactional outbox. The outbox row SHALL be committed in the same transaction as the change that caused it. Catalogs SHALL NOT publish product events directly to the broker.

#### Scenario: Commit
- **WHEN** a product is created
- **THEN** the product row and one `ProductCreatedV1` outbox row are committed together

#### Scenario: Rollback
- **WHEN** the transaction rolls back
- **THEN** no outbox row exists

### Requirement: Event payloads match the shared contracts
Each published event SHALL carry exactly the fields of its shared contract: created and updated events carry id, name, category id, category name and stock; debited and replenished events carry product id, the new stock and the quantity.

#### Scenario: Created payload
- **WHEN** a product is created
- **THEN** the event has the product id, name, category id, category name and available stock

### Requirement: Domain events without a contract are not published
Domain events that have no shared contract (price, threshold, brand, category and supplier changes) SHALL NOT be published to the broker.

#### Scenario: Price change
- **WHEN** a product price changes
- **THEN** no outbox row is written for it

### Requirement: Supplier events are consumed idempotently
Catalogs SHALL consume `SupplierCreatedV1`, `SupplierUpdatedV1` and `SupplierDeletedV1`. Creating or updating SHALL upsert the supplier by id. Deleting SHALL mark the supplier removed and SHALL NOT delete products. Redelivery of the same message id SHALL have no additional effect.

#### Scenario: Duplicate delivery
- **WHEN** the same supplier-created message is delivered twice
- **THEN** one supplier row exists

#### Scenario: Supplier update
- **WHEN** a supplier-updated message arrives for an existing supplier
- **THEN** the supplier name changes and the product view shows the new name

### Requirement: Failed consumption is retried then dead-lettered
A message whose handler fails SHALL be retried with backoff and then moved to a dead-letter queue, with the failure logged.

#### Scenario: Persistent failure
- **WHEN** a handler keeps failing
- **THEN** the message ends in the dead-letter queue after the retry limit
