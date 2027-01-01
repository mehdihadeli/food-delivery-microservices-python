from dataclasses import dataclass
from typing import TypedDict
from uuid import UUID

import pytest
from pydantic import BaseModel, Field

from platform_testing import data, fake, fake_many, seed_fakes


@dataclass
class Customer:
    id: UUID
    name: str
    age: int


class Product(BaseModel):
    name: str
    price: float = Field(gt=0)


class Point(TypedDict):
    x: int
    y: int


def should_populate_every_field_when_faking_a_dataclass() -> None:
    customer = fake(Customer)

    assert isinstance(customer.id, UUID)
    assert customer.name


def should_respect_constraints_when_faking_a_pydantic_model() -> None:
    assert fake(Product).price > 0


def should_support_typed_dicts_when_faking() -> None:
    point = fake(Point)

    assert set(point) == {"x", "y"}


def should_pin_fields_when_overrides_are_given() -> None:
    assert fake(Customer, name="Ada").name == "Ada"


def should_build_distinct_items_when_faking_many() -> None:
    customers = fake_many(Customer, 3, age=30)

    assert len({customer.id for customer in customers}) == 3
    assert {customer.age for customer in customers} == {30}


def should_repeat_values_when_seed_is_reset() -> None:
    seed_fakes(1234)
    first = (fake(Customer), data.email())
    seed_fakes(1234)
    second = (fake(Customer), data.email())

    assert first == second


def should_reject_unsupported_types_when_faking() -> None:
    with pytest.raises(TypeError, match="Cannot generate data"):
        fake(int)
