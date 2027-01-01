"""Maps product domain events to the integration events other services consume."""

from catalogs.products.features.creating_product.v1.events.domain.product_created import (
    ProductCreated,
)
from catalogs.products.features.debiting_product_stock.v1.events.domain.product_stock_debited import (  # noqa: E501
    ProductStockDebited,
)
from catalogs.products.features.replenishing_product_stock.v1.events.domain.product_stock_replenished import (  # noqa: E501
    ProductStockReplenished,
)
from food_delivery_contracts.catalogs.events import (
    ProductCreatedV1,
    ProductStockDebitedV1,
    ProductStockReplenishedV1,
)
from platform_abstractions.events import DomainEvent, IntegrationEventMapper


class ProductIntegrationEventMapper(IntegrationEventMapper):
    """Only the events whose contracts can be filled from the domain event are mapped.

    `ProductUpdatedV1` needs category and stock data that the update slice supplies, so it is
    mapped when that slice is ported. Unmapped events return `None` and stay internal.
    """

    def map_to_integration_event(self, domain_event: DomainEvent) -> object | None:
        match domain_event:
            case ProductCreated():
                return ProductCreatedV1(
                    id=domain_event.product_id,
                    name=domain_event.name,
                    category_id=domain_event.category_id,
                    category_name=domain_event.category_name,
                    stock=domain_event.available_stock,
                )
            case ProductStockDebited():
                return ProductStockDebitedV1(
                    product_id=domain_event.product_id,
                    new_stock=domain_event.available_stock,
                    debited_quantity=domain_event.debited_quantity,
                )
            case ProductStockReplenished():
                return ProductStockReplenishedV1(
                    product_id=domain_event.product_id,
                    new_stock=domain_event.available_stock,
                    replenished_quantity=domain_event.replenished_quantity,
                )
            case _:
                return None
