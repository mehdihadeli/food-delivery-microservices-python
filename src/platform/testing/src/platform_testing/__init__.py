"""Shared test infrastructure for the platform: containers, fake auth, assertions and fakes.

The pytest fixtures live in `platform_testing.plugin`, which pytest loads automatically.
"""

from dirty_equals import (
    AnyThing,
    Contains,
    IsDatetime,
    IsDict,
    IsInstance,
    IsList,
    IsNow,
    IsPartialDict,
    IsPositiveInt,
    IsStr,
    IsUUID,
)

from platform_testing.assertions import (
    HttpResponseAssertions,
    assert_equivalent,
    assert_response,
    equivalence_differences,
)
from platform_testing.auth import FakeJwtIssuer
from platform_testing.constants import (
    ADMIN_USER,
    DEFAULT_TIMEOUT_SECONDS,
    NORMAL_USER,
    TEST_BASE_URL,
    FakeUser,
)
from platform_testing.containers import (
    ContainerFixture,
    DockerUnavailableError,
    MongoFixture,
    PostgresFixture,
    RabbitMqFixture,
    RedisFixture,
)
from platform_testing.factory import AppConfigurator, ApplicationFactory, CreateApp
from platform_testing.faker import data, fake, fake_many, seed_fakes
from platform_testing.http_server import FakeHttpServer
from platform_testing.live_server import LiveServer
from platform_testing.messages import MessageSpy, ReceivedMessage
from platform_testing.mocking import assert_not_received, assert_received, substitute_for
from platform_testing.options import TestingOptions
from platform_testing.shared_fixture import (
    ApplicationDefinition,
    ContainerKind,
    Seeder,
    SharedFixture,
)
from platform_testing.waiting import Observer, wait_until

__all__ = [
    "ADMIN_USER",
    "DEFAULT_TIMEOUT_SECONDS",
    "NORMAL_USER",
    "TEST_BASE_URL",
    "AnyThing",
    "AppConfigurator",
    "ApplicationDefinition",
    "ApplicationFactory",
    "ContainerFixture",
    "ContainerKind",
    "Contains",
    "CreateApp",
    "DockerUnavailableError",
    "FakeHttpServer",
    "FakeJwtIssuer",
    "FakeUser",
    "HttpResponseAssertions",
    "IsDatetime",
    "IsDict",
    "IsInstance",
    "IsList",
    "IsNow",
    "IsPartialDict",
    "IsPositiveInt",
    "IsStr",
    "IsUUID",
    "LiveServer",
    "MessageSpy",
    "MongoFixture",
    "Observer",
    "PostgresFixture",
    "RabbitMqFixture",
    "ReceivedMessage",
    "RedisFixture",
    "Seeder",
    "SharedFixture",
    "TestingOptions",
    "assert_equivalent",
    "assert_not_received",
    "assert_received",
    "assert_response",
    "data",
    "equivalence_differences",
    "fake",
    "fake_many",
    "seed_fakes",
    "substitute_for",
    "wait_until",
]
