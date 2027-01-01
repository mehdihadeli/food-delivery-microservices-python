"""Settings, client creation, health ping and container wiring."""

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from dishka import Provider, Scope, make_async_container
from pydantic import ValidationError
from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import ConfigurationError, ServerSelectionTimeoutError

from platform_abstractions.events import (
    AggregatesDomainEventsRequestStorage,
    DomainEventPublisher,
)
from platform_abstractions.persistence import UnitOfWork
from platform_core.di import CoreProvider
from platform_persistence_mongo.client import create_client, get_database
from platform_persistence_mongo.context import MongoDbContext, TransactionSupport
from platform_persistence_mongo.di import MongoProvider
from platform_persistence_mongo.health import MongoPinger
from platform_persistence_mongo.options import MongoOptions
from platform_persistence_mongo.transaction_behavior import MongoTransactionBehavior
from platform_persistence_mongo.unit_of_work import MongoUnitOfWork

URI = "mongodb://user:secret@localhost:27017/appdb"


def should_read_settings_from_the_environment_when_none_are_passed(monkeypatch) -> None:
    monkeypatch.setenv("MONGO_CONNECTION_STRING", URI)
    monkeypatch.setenv("MONGO_DATABASE_NAME", "orders")
    monkeypatch.setenv("MONGO_MAX_POOL_SIZE", "7")

    options = MongoOptions()

    assert options.connection_string is not None
    assert options.connection_string.get_secret_value() == URI
    assert options.database_name == "orders"
    assert options.max_pool_size == 7
    assert options.uuid_representation == "standard"


def should_hide_the_connection_string_when_printing_options() -> None:
    assert "secret" not in repr(MongoOptions(connection_string=URI))


def should_reject_invalid_pool_sizes_when_validating_options() -> None:
    with pytest.raises(ValidationError):
        MongoOptions(max_pool_size=0)


def should_fail_when_no_connection_string_is_configured() -> None:
    with pytest.raises(ValueError, match="MONGO_CONNECTION_STRING"):
        create_client(MongoOptions())


async def should_create_a_timezone_aware_client_when_options_are_valid() -> None:
    client = create_client(MongoOptions(connection_string=URI, max_pool_size=5))

    try:
        assert client.options.pool_options.max_pool_size == 5
        assert client.codec_options.tz_aware is True
        assert client.codec_options.uuid_representation == 4  # UuidRepresentation.STANDARD
    finally:
        await client.close()


async def should_use_the_database_named_in_the_connection_string_when_none_is_configured() -> None:
    options = MongoOptions(connection_string=URI)
    client = create_client(options)

    try:
        assert get_database(client, options).name == "appdb"
    finally:
        await client.close()


async def should_prefer_the_configured_database_name_when_both_are_present() -> None:
    options = MongoOptions(connection_string=URI, database_name="override")
    client = create_client(options)

    try:
        assert get_database(client, options).name == "override"
    finally:
        await client.close()


async def should_fail_when_no_database_can_be_determined() -> None:
    options = MongoOptions(connection_string="mongodb://localhost:27017")
    client = create_client(options)

    try:
        with pytest.raises(ConfigurationError):
            get_database(client, options)
    finally:
        await client.close()


async def should_report_healthy_when_the_server_answers_the_ping() -> None:
    client = MagicMock()
    client.admin.command = AsyncMock()

    assert await MongoPinger(client).ping() is True
    client.admin.command.assert_awaited_once_with("ping")


async def should_propagate_the_failure_when_the_server_is_unreachable() -> None:
    client = MagicMock()
    client.admin.command = AsyncMock(side_effect=ServerSelectionTimeoutError("no server"))

    with pytest.raises(ServerSelectionTimeoutError):
        await MongoPinger(client).ping()


async def should_wire_request_scoped_services_when_the_container_is_built() -> None:
    host = Provider(scope=Scope.REQUEST)
    host.provide(lambda: AsyncMock(spec=DomainEventPublisher), provides=DomainEventPublisher)
    options = MongoOptions(connection_string=URI)
    container = make_async_container(CoreProvider(), MongoProvider(options=options), host)

    async with container() as request:
        context = await request.get(MongoDbContext)
        unit_of_work = await request.get(UnitOfWork)
        concrete = await request.get(MongoUnitOfWork)
        behavior = await request.get(MongoTransactionBehavior)
        storage = await request.get(AggregatesDomainEventsRequestStorage)

        assert unit_of_work is concrete
        assert concrete.context is context
        assert isinstance(behavior, MongoTransactionBehavior)
        assert storage is not None
        assert context.database.name == "appdb"
    await container.close()


async def should_share_client_and_probe_between_requests_when_the_container_lives_on() -> None:
    host = Provider(scope=Scope.REQUEST)
    host.provide(lambda: AsyncMock(spec=DomainEventPublisher), provides=DomainEventPublisher)
    container = make_async_container(
        CoreProvider(), MongoProvider(options=MongoOptions(connection_string=URI)), host
    )

    async with container() as first:
        first_context = await first.get(MongoDbContext)
    async with container() as second:
        second_context = await second.get(MongoDbContext)

    assert first_context is not second_context
    client = await container.get(AsyncMongoClient[dict[str, Any]])
    assert client is await container.get(AsyncMongoClient[dict[str, Any]])
    assert await container.get(TransactionSupport) is await container.get(TransactionSupport)
    assert isinstance(await container.get(AsyncDatabase[dict[str, Any]]), AsyncDatabase)
    await container.close()
