"""Generates fake data, substitutes a collaborator, and verifies a fake JWT offline."""

import asyncio
from dataclasses import dataclass
from logging import getLogger
from typing import Protocol

from platform_testing import FakeJwtIssuer, assert_received, fake, fake_many, substitute_for

logger = getLogger(__name__)


@dataclass
class Restaurant:
    name: str
    city: str
    rating: float


class MenuClient(Protocol):
    def menu_for(self, restaurant_id: str) -> list[str]: ...


async def _validate(issuer: FakeJwtIssuer, token: str) -> str:
    principal = await issuer.validator().validate(token)
    return principal.subject


def run_demo() -> None:
    restaurant = fake(Restaurant, name="Pizza Palace")
    print(f"fake restaurant: {restaurant.name} in {restaurant.city}")  # noqa: T201
    print(f"fake batch size: {len(fake_many(Restaurant, 3))}")  # noqa: T201

    client = substitute_for(MenuClient, menu_for=["Margherita", "Pepperoni"])
    print(f"substitute menu: {client.menu_for('pizza-palace')}")  # noqa: T201
    assert_received(client.menu_for, "pizza-palace", times=1)
    print("assert_received: menu_for called once")  # noqa: T201

    issuer = FakeJwtIssuer()
    token = issuer.issue()
    subject = asyncio.run(_validate(issuer, token))
    logger.debug("Validated token for subject %s", subject)
    print(f"fake JWT validated, subject set: {bool(subject)}")  # noqa: T201
