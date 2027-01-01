from collections.abc import Iterator

import pytest

from platform_core.mediator import reset_mediator_registry


@pytest.fixture(autouse=True)
def _reset_mediator() -> Iterator[None]:
    reset_mediator_registry()
    yield
    reset_mediator_registry()
