"""Catalogs integration events (wire names are listed in `WIRE_NAMES`)."""

from pydantic.dataclasses import dataclass

from food_delivery_contracts.types import EntityId, NonBlankStr, Quantity, Stock
from platform_core.events import IntegrationEventBase


@dataclass(frozen=True, kw_only=True)
class ProductCreatedV1(IntegrationEventBase):
    id: EntityId
    name: NonBlankStr
    category_id: EntityId
    category_name: NonBlankStr
    stock: Stock


@dataclass(frozen=True, kw_only=True)
class ProductUpdatedV1(IntegrationEventBase):
    id: EntityId
    name: NonBlankStr
    category_id: EntityId
    category_name: NonBlankStr
    stock: Stock


@dataclass(frozen=True, kw_only=True)
class ProductStockDebitedV1(IntegrationEventBase):
    product_id: EntityId
    new_stock: Stock
    debited_quantity: Quantity


@dataclass(frozen=True, kw_only=True)
class ProductStockReplenishedV1(IntegrationEventBase):
    product_id: EntityId
    new_stock: Stock
    replenished_quantity: Quantity


@dataclass(frozen=True, kw_only=True)
class SupplierCreatedV1(IntegrationEventBase):
    id: EntityId
    name: NonBlankStr


@dataclass(frozen=True, kw_only=True)
class SupplierUpdatedV1(IntegrationEventBase):
    id: EntityId
    name: NonBlankStr


@dataclass(frozen=True, kw_only=True)
class SupplierDeletedV1(IntegrationEventBase):
    id: EntityId


WIRE_NAMES: dict[type, str] = {
    ProductCreatedV1: "catalogs.product-created.v1",
    ProductUpdatedV1: "catalogs.product-updated.v1",
    ProductStockDebitedV1: "catalogs.product-stock-debited.v1",
    ProductStockReplenishedV1: "catalogs.product-stock-replenished.v1",
    SupplierCreatedV1: "catalogs.supplier-created.v1",
    SupplierUpdatedV1: "catalogs.supplier-updated.v1",
    SupplierDeletedV1: "catalogs.supplier-deleted.v1",
}
