"""Deployment environment names and helpers (``APP_ENVIRONMENT``)."""

import os

ENVIRONMENT_VARIABLE = "APP_ENVIRONMENT"


class Environments:
    DEVELOPMENT = "Development"
    STAGING = "Staging"
    PRODUCTION = "Production"
    TEST = "Test"
    DOCKER = "Docker"
    DEPENDENCY_TEST = "DependencyTest"


def current_environment() -> str:
    """The configured environment; Production when nothing is set (the safe default)."""
    return os.environ.get(ENVIRONMENT_VARIABLE, "").strip() or Environments.PRODUCTION


def _is(environment: str | None, expected: str) -> bool:
    return (environment or current_environment()).casefold() == expected.casefold()


def is_development(environment: str | None = None) -> bool:
    return _is(environment, Environments.DEVELOPMENT)


def is_test(environment: str | None = None) -> bool:
    return _is(environment, Environments.TEST)


def is_production(environment: str | None = None) -> bool:
    return _is(environment, Environments.PRODUCTION)
