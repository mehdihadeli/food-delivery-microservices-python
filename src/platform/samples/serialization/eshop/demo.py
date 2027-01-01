"""Serializes one order with each format and checks that it decodes to an equal value."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from eshop.models import Order, OrderLine
from platform_serialization import JsonSerializer, MessagePackSerializer

if TYPE_CHECKING:
    from platform_abstractions.serialization import Serializer


def sample_order() -> Order:
    return Order(
        order_id=UUID("3f1c2a8e-5b7d-4e2a-9c1f-0a1b2c3d4e5f"),
        placed_at=datetime(2025, 1, 15, 12, 30, tzinfo=UTC),
        customer_email="customer@example.com",
        lines=[
            OrderLine(
                product_id=UUID("11111111-1111-4111-8111-111111111111"),
                name="Margherita pizza",
                quantity=2,
                unit_price=Decimal("8.50"),
            ),
            OrderLine(
                product_id=UUID("22222222-2222-4222-8222-222222222222"),
                name="Sparkling water",
                quantity=1,
                unit_price=Decimal("1.25"),
            ),
        ],
    )


def run_demo() -> None:
    order = sample_order()
    serializers: dict[str, Serializer] = {
        "json": JsonSerializer(),
        "message_pack": MessagePackSerializer(),
    }
    for name, serializer in serializers.items():
        payload = serializer.serialize(order)
        restored = serializer.deserialize(payload, Order)
        status = "ok" if restored == order else "MISMATCH"
        print(  # noqa: T201
            f"{name:<12} {len(payload):>5} bytes  total={restored.total}  round-trip={status}"
        )
