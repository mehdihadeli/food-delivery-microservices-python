# food-delivery-contracts

Integration events and authorization names shared by every food delivery service. Import it as `food_delivery_contracts`.

The package depends only on `platform-core` (for the integration event base) and pydantic. It never imports a service, and a test enforces that. Platform packages never import this package.

## Contents

| Module | Content |
|---|---|
| `food_delivery_contracts.catalogs.events` | `ProductCreatedV1`, `ProductUpdatedV1`, `ProductStockDebitedV1`, `ProductStockReplenishedV1`, `SupplierCreatedV1`, `SupplierUpdatedV1`, `SupplierDeletedV1` |
| `food_delivery_contracts.customers.events` | `CustomerCreatedV1`, `CustomerUpdatedV1`, `RestockSubscriptionCreatedV1` |
| `food_delivery_contracts.identity.events` | `UserRegisteredV1`, `UserStateUpdatedV1` |
| `food_delivery_contracts.identity.user_state` | `UserState` (`active`, `locked`) |
| `food_delivery_contracts.authorization` | `Roles`, `Policies`, `Permissions`, `Scopes`, `to_scope`, `to_permission` |
| `food_delivery_contracts.resources` | Kebab-case names of databases, caches and APIs |

## Events

Each event is a frozen pydantic dataclass that extends `IntegrationEventBase`, so it carries a `message_id` and a `created` time. Validation runs when the event is built and when it is deserialized: ids and quantities must be positive, stock must not be negative (zero is valid), names must not be blank, emails must be valid and identity ids must not be the empty UUID.

Fields are snake_case on the wire. Importing the package registers a stable, versioned wire name for each event with the default `TypeMapper`, for example `catalogs.product-created.v1`. `register_contracts(type_mapper)` registers the same names with another mapper. Adding a field is backward compatible when it has a default. Any other change needs a new `V2` event next to the old one.

## Authorization

A permission such as `catalogs.write` appears as the scope `catalogs:write` in tokens. `to_scope` and `to_permission` convert between the two.

## Tests

```bash
uv run pytest --no-cov src/shared/contracts
```
