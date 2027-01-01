import pytest

from platform_web import (
    Environments,
    current_environment,
    is_development,
    is_production,
    is_test,
)


def should_default_to_production_when_variable_is_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENVIRONMENT", raising=False)

    assert current_environment() == Environments.PRODUCTION
    assert is_production()


def should_read_environment_when_variable_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENVIRONMENT", "development")

    assert is_development()
    assert not is_test()


def should_compare_case_insensitively_when_environment_is_passed() -> None:
    assert is_test("TEST")
    assert not is_development("Production")
