from decimal import Decimal

from catalogs.products.features.creating_product.v1.events.domain.product_created import (
    ProductCreated,
)
from catalogs.products.features.debiting_product_stock.v1.events.domain.product_stock_debited import (  # noqa: E501
    ProductStockDebited,
)
from catalogs.products.features.replenishing_product_stock.v1.events.domain.product_stock_replenished import (  # noqa: E501
    ProductStockReplenished,
)
from catalogs.products.features.updating_product.v1.events.domain.product_updated import (
    ProductUpdated,
)
from catalogs.products.integration_event_mapper import ProductIntegrationEventMapper
from food_delivery_contracts.catalogs.events import (
    ProductCreatedV1,
    ProductStockDebitedV1,
    ProductStockReplenishedV1,
)


def _product_created() -> ProductCreated:
    return ProductCreated(
        product_id=1,
        name="Green tea",
        description=None,
        price=Decimal("9.50"),
        size="M",
        color="BLUE",
        status="AVAILABLE",
        product_type="FOOD",
        category_id=12,
        category_name="Beverages",
        supplier_id=13,
        brand_id=11,
        available_stock=5,
        restock_threshold=3,
        max_stock_threshold=20,
    )


def should_map_product_created_to_contract_when_domain_event_is_created() -> None:
    mapper = ProductIntegrationEventMapper()

    event = mapper.map_to_integration_event(_product_created())

    assert isinstance(event, ProductCreatedV1)
    assert event.id == 1
    assert event.name == "Green tea"
    assert event.category_id == 12
    assert event.category_name == "Beverages"
    assert event.stock == 5


def should_map_stock_debited_to_contract_when_domain_event_is_debited() -> None:
    mapper = ProductIntegrationEventMapper()
    domain_event = ProductStockDebited(product_id=1, debited_quantity=2, available_stock=3)

    event = mapper.map_to_integration_event(domain_event)

    assert isinstance(event, ProductStockDebitedV1)
    assert event.product_id == 1
    assert event.new_stock == 3
    assert event.debited_quantity == 2


def should_map_stock_replenished_to_contract_when_domain_event_is_replenished() -> None:
    mapper = ProductIntegrationEventMapper()
    domain_event = ProductStockReplenished(product_id=1, replenished_quantity=4, available_stock=7)

    event = mapper.map_to_integration_event(domain_event)

    assert isinstance(event, ProductStockReplenishedV1)
    assert event.product_id == 1
    assert event.new_stock == 7
    assert event.replenished_quantity == 4


def should_return_none_when_domain_event_has_no_contract() -> None:
    mapper = ProductIntegrationEventMapper()
    domain_event = ProductUpdated(product_id=1, name="Green tea", status="AVAILABLE")

    event = mapper.map_to_integration_event(domain_event)

    assert event is None
