# catalogs-products-api Specification

## Purpose

TBD - created by archiving change port-catalogs-service. Update Purpose after archive.

## Requirements

### Requirement: Create a product
`POST /api/v1/products` SHALL create a product from name, price, stock, restock threshold, maximum threshold, dimensions, size, category id, supplier id, brand id, optional description, color, status, product type and images. It SHALL respond 201 with the new product id and a `Location` header pointing to the get-by-id route. Invalid input SHALL respond 422 problem details. Unknown references SHALL respond 404 problem details.

#### Scenario: Valid product
- **WHEN** an authorized writer posts a valid body
- **THEN** the response is 201, the body contains the id, and `Location` resolves to the product

#### Scenario: Unknown category
- **WHEN** the body names a category that does not exist
- **THEN** the response is 404 problem details and no product exists

### Requirement: Update a product
`POST /api/v1/products/{id}` SHALL update details, price, thresholds, category, brand and supplier and respond 204. A missing product, category, brand or supplier SHALL respond 404.

#### Scenario: Update succeeds
- **WHEN** a writer updates an existing product with valid values
- **THEN** the response is 204 and a later read returns the new values

### Requirement: Get a product by id
`GET /api/v1/products/{id}` SHALL return the product with its brand, category and supplier ids, stock, dimensions and images, and SHALL respond 404 when it does not exist. An id below 1 SHALL respond 422.

#### Scenario: Missing product
- **WHEN** a reader requests an id that does not exist
- **THEN** the response is 404 problem details

### Requirement: List products
`GET /api/v1/products` SHALL return a page of products ordered by creation time descending, then id. It SHALL accept `pageNumber` (default 1), `pageSize` (default 10, at most 100), `filters` and `sortOrder`. Filters SHALL be allowed on id, name, category id and price; sorting on id, name and category id. An unknown field, or a page value below 1, SHALL respond 422 problem details. The response SHALL carry the total item count.

#### Scenario: Filter by name
- **WHEN** `filters=name@=phone` is sent
- **THEN** only products whose name contains "phone" are returned

#### Scenario: Unknown filter field
- **WHEN** `filters=color==red` is sent
- **THEN** the response is 422 problem details naming the field

#### Scenario: Stable pages
- **WHEN** the same page is requested twice with no writes between
- **THEN** both responses contain the same items in the same order

### Requirement: Products view
`GET /api/v1/products/products-view/{page}/{pageSize}` SHALL return product id, name, category name and supplier name from the read model, ordered by name then id. A page or page size below 1 SHALL respond 422.

#### Scenario: Created product appears
- **WHEN** a product is created and its event handlers finish
- **THEN** the view lists the product with its category and supplier names

### Requirement: Debit stock
`POST /api/v1/products/{productId}/debit-stock` SHALL accept a positive quantity and respond 204. A missing product SHALL respond 404. A quantity above the available stock SHALL respond 409 problem details.

#### Scenario: Debit more than available
- **WHEN** the quantity exceeds the available stock
- **THEN** the response is 409 and stock is unchanged

### Requirement: Replenish stock
`POST /api/v1/products/{productId}/replenish-stock` SHALL accept a positive `quantity` and respond 204. A result above the maximum threshold SHALL respond 409. A missing product SHALL respond 404.

#### Scenario: Replenish within maximum
- **WHEN** a writer replenishes within the maximum threshold
- **THEN** the response is 204 and available stock increases

### Requirement: Versioned and documented routes
All routes SHALL be served under version 1 and SHALL appear in the OpenAPI document with their request and response models and error responses.

#### Scenario: OpenAPI lists routes
- **WHEN** the OpenAPI document is fetched
- **THEN** every route above is listed with 401 and 403 responses where authorization applies
