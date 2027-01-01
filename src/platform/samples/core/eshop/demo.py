"""Sends food e-shop commands through ScopedMediator."""

from decimal import Decimal
from typing import Any

from eshop.commands import PlaceOrder, PlaceOrderHandler
from platform_core.mediator import ScopedMediator, register_handlers


class TransientResolver:
    """Creates each dependency with its no-argument constructor.

    A real application resolves handlers from its DI container; this stand-in keeps the
    sample runnable without one.
    """

    async def resolve[T](self, dependency_type: type[T]) -> T:
        instance: Any = dependency_type()
        return instance


async def run_demo() -> None:
    register_handlers(PlaceOrderHandler)
    mediator = ScopedMediator(TransientResolver())
    command = PlaceOrder(
        customer_email="ada@example.com",
        item_name="Margherita pizza",
        unit_price=Decimal("9.50"),
        quantity=2,
    )
    confirmation = await mediator.send(command)
    print(f"confirmation={confirmation}")  # noqa: T201
