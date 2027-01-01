from collections.abc import Iterator

import pytest

from platform_core.mediator import reset_mediator_registry


@pytest.fixture(autouse=True)
def clean_mediator_registry() -> Iterator[None]:
    """mediatr keeps handlers in process-wide dictionaries; isolate every test from the rest."""
    reset_mediator_registry()
    yield
    reset_mediator_registry()
