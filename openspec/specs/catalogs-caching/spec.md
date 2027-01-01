# catalogs-caching Specification

## Purpose

TBD - created by archiving change port-catalogs-service. Update Purpose after archive.

## Requirements

### Requirement: Product-by-id is cached
Get-product-by-id SHALL read from a cache keyed by product id and fall back to the database on a miss, storing the result for five minutes. A missing product SHALL NOT be cached.

#### Scenario: Miss then hit
- **WHEN** the same product is read twice
- **THEN** the database is queried once

#### Scenario: Not found
- **WHEN** a missing product is read twice
- **THEN** the database is queried both times

### Requirement: Writes invalidate the cache
Every committed change to a product (update, price, thresholds, brand, category, supplier, stock debit, stock replenish) SHALL remove its cache entry. A rolled-back change SHALL NOT.

#### Scenario: After update
- **WHEN** a product is updated and then read
- **THEN** the read returns the updated values

### Requirement: Cache failure does not fail requests
If the cache is unavailable, Catalogs SHALL log the error and serve the request from the database.

#### Scenario: Cache down
- **WHEN** the cache backend raises an error
- **THEN** the response is the same as with a cache miss
