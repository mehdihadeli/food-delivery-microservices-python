import pytest

from catalogs_testkit.application import catalogs_application_definition
from platform_testing.shared_fixture import ApplicationDefinition


@pytest.fixture(scope="session")
def application_definition() -> ApplicationDefinition:
    return catalogs_application_definition()
