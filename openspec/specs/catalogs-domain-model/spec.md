# catalogs-domain-model Specification

## Purpose

TBD - created by archiving change port-catalogs-service. Update Purpose after archive.

## Requirements

### Requirement: Value objects reject invalid values
Catalogs value objects SHALL be immutable and SHALL reject invalid input with a domain error when created. Text values (name, size, description, code, product information title and content) SHALL NOT be null or blank. Ids, price, dimensions and thresholds SHALL be greater than zero.

#### Scenario: Blank name
- **WHEN** a product name is created from a blank string
- **THEN** creation fails with a domain error

#### Scenario: Non-positive price
- **WHEN** a price of 0 or a negative amount is created
- **THEN** creation fails with a domain error

### Requirement: Stock keeps its thresholds consistent
A product stock value SHALL hold available quantity, restock threshold and maximum threshold. Available quantity SHALL be zero or more, and SHALL NOT exceed the maximum threshold. The restock threshold SHALL be greater than zero and SHALL NOT exceed the maximum threshold.

#### Scenario: Available above maximum
- **WHEN** stock is created with available 30 and maximum 20
- **THEN** creation fails with a max-stock-threshold-reached error

#### Scenario: Stock can reach zero
- **WHEN** the last available unit is debited
- **THEN** the product has available stock 0 and no error is raised

### Requirement: Product creation validates references
Creating a product SHALL require that its supplier, brand and category exist. A missing reference SHALL fail with a not-found domain error that names the missing id, and no product SHALL be created.

#### Scenario: Unknown brand
- **WHEN** a product is created with a brand id that does not exist
- **THEN** creation fails with a brand not-found error and no event is raised

### Requirement: Product price changes
Changing a product price SHALL set the new price and raise a price-changed event. Setting the price to its current value SHALL do nothing and raise no event.

#### Scenario: Same price
- **WHEN** the price is changed to the value it already has
- **THEN** no event is raised

### Requirement: Debiting stock
Debiting a product SHALL treat the quantity as its absolute value, SHALL fail with an insufficient-stock error when the available quantity is lower, and otherwise SHALL reduce available stock and return the quantity removed. The product SHALL raise a stock-debited event, and SHALL also raise a restock-threshold-reached event when the new available quantity is at or below the restock threshold.

#### Scenario: Insufficient stock
- **WHEN** 5 units are debited from a product with 3 available
- **THEN** an insufficient-stock error is raised and stock is unchanged

#### Scenario: Threshold reached
- **WHEN** a debit leaves the available quantity equal to the restock threshold
- **THEN** both a stock-debited event and a restock-threshold-reached event are raised

### Requirement: Replenishing stock
Replenishing a product SHALL fail with a max-stock-threshold-reached error when the resulting quantity would exceed the maximum threshold. Otherwise it SHALL increase available stock and raise a stock-replenished event.

#### Scenario: Above maximum
- **WHEN** replenishing would make available stock exceed the maximum threshold
- **THEN** the product is unchanged and an error is raised

### Requirement: Changing thresholds
Changing the maximum threshold SHALL store the new value (not the old one) and raise a max-threshold-changed event. Changing the restock threshold SHALL store the new value and raise a restock-threshold-changed event. A new maximum lower than the available quantity SHALL be rejected.

#### Scenario: New maximum applied
- **WHEN** the maximum threshold is changed from 20 to 40
- **THEN** the product reports a maximum threshold of 40

### Requirement: Changing brand, category and supplier
Changing a product brand, category or supplier SHALL verify that the target exists, store it, and raise a matching changed event.

#### Scenario: Unknown supplier
- **WHEN** a product is moved to a supplier that does not exist
- **THEN** a supplier not-found error is raised and the supplier is unchanged

### Requirement: Product images
A product SHALL keep a list of images, each with a URL and a main flag. Adding images SHALL append them to the product. At most one image SHALL be main.

#### Scenario: Image added
- **WHEN** an image is added to a product
- **THEN** the product lists that image

### Requirement: Product update raises an update event
Changing product details SHALL raise a product-updated event.

#### Scenario: Details changed
- **WHEN** product details are changed
- **THEN** a product-updated event is raised once
