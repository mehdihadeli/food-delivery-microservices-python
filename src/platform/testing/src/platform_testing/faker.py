"""Test-data generation (AutoBogus equivalent): polyfactory for types, Faker for values."""

from dataclasses import is_dataclass
from typing import Any, cast, is_typeddict

from faker import Faker
from polyfactory.factories import DataclassFactory
from polyfactory.factories.base import BaseFactory
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.factories.typed_dict_factory import TypedDictFactory
from pydantic import BaseModel

data = Faker()
"""Faker instance for individual values (`data.email()`, `data.uuid4()`, ...)."""

_factories: dict[type, type[BaseFactory[Any]]] = {}


def _factory_for(model: type) -> type[BaseFactory[Any]]:
    cached = _factories.get(model)
    if cached is not None:
        return cached
    if isinstance(model, type) and issubclass(model, BaseModel):
        factory = ModelFactory.create_factory(model)
    elif is_dataclass(model):
        factory = DataclassFactory.create_factory(model)
    elif is_typeddict(model):
        factory = TypedDictFactory.create_factory(cast("Any", model))
    else:
        message = (
            f"Cannot generate data for {model!r}: use a pydantic model, dataclass or TypedDict."
        )
        raise TypeError(message)
    _factories[model] = factory
    return factory


def fake[T](model: type[T], **overrides: Any) -> T:  # noqa: ANN401
    """Builds a populated instance of `model`; `overrides` pin specific fields."""
    return cast("T", _factory_for(model).build(**overrides))


def fake_many[T](model: type[T], count: int, **overrides: Any) -> list[T]:  # noqa: ANN401
    """Builds `count` populated instances of `model`."""
    return cast("list[T]", _factory_for(model).batch(count, **overrides))


def seed_fakes(seed: int) -> None:
    """Makes generated data reproducible (log the seed to replay a failing run)."""
    BaseFactory.seed_random(seed)
    data.seed_instance(seed)
