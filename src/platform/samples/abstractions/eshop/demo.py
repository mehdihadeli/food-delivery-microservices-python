"""Builds a query specification with the backend-neutral criteria DSL and prints its parts."""

from logging import getLogger

from platform_abstractions.specification import Field, Specification

logger = getLogger(__name__)


def run_demo() -> None:
    price = Field("price")
    cuisine = Field("cuisine")
    spec: Specification[object] = (
        Specification()
        .where(cuisine.is_in(["Italian", "Japanese"]) & price.le(25))
        .where(~Field("closed").eq(value=True))
        .order_by("rating", descending=True)
        .window(skip=0, take=10)
    )
    logger.debug("Built specification %s", spec)
    print(f"criteria: {spec.criteria}")  # noqa: T201
    print(f"sorts: {spec.sorts}")  # noqa: T201
    print(f"window: skip={spec.skip} take={spec.take}")  # noqa: T201
