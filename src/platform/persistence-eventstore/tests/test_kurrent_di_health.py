"""KurrentDB adapters against a mocked client, plus health and container wiring."""

from dataclasses import dataclass
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from dishka import Provider, Scope, make_async_container, provide
from kurrentdbclient import StreamState
from kurrentdbclient.exceptions import NotFoundError, WrongCurrentVersionError

from platform_abstractions.events import AggregatesDomainEventsRequestStorage
from platform_abstractions.messages import StreamEventEnvelope, StreamEventMetadata
from platform_abstractions.persistence import (
    AggregateStore,
    EventStore,
    ExpectedStreamVersion,
    ReadProjectionPublisher,
    SubscriptionCheckpointRepository,
)
from platform_core.di import CoreProvider
from platform_core.events import DomainEventBase
from platform_core.exceptions import NotFoundException
from platform_core.type_mapper import default_type_mapper
from platform_persistence_eventstore.checkpoints import (
    CHECKPOINT_EVENT_TYPE,
    InMemoryCheckpointRepository,
    KurrentCheckpointRepository,
)
from platform_persistence_eventstore.client import connect_client, enable_tracing
from platform_persistence_eventstore.di import EventStoreProvider
from platform_persistence_eventstore.errors import WrongExpectedVersionException
from platform_persistence_eventstore.event_store import KurrentEventStore
from platform_persistence_eventstore.health import KurrentPinger
from platform_persistence_eventstore.options import EventStoreOptions
from platform_persistence_eventstore.subscription import EventStoreSubscriptionToAll


@dataclass(frozen=True, kw_only=True)
class KurrentSampleEvent(DomainEventBase):
    n: int


default_type_mapper.register(KurrentSampleEvent)


def envelope(n: int = 1) -> StreamEventEnvelope[object]:
    event = KurrentSampleEvent(n=n)
    return StreamEventEnvelope(
        data=event, metadata=StreamEventMetadata(event_id=str(event.event_id), stream_position=0)
    )


def mock_client() -> MagicMock:
    client = MagicMock()
    for name in (
        "append_to_stream",
        "get_stream",
        "get_current_version",
        "get_commit_position",
        "set_stream_metadata",
        "close",
        "connect",
    ):
        setattr(client, name, AsyncMock())
    return client


async def should_ping_by_reading_the_commit_position_when_checking_health() -> None:
    client = mock_client()

    assert await KurrentPinger(client).ping() is True
    client.get_commit_position.assert_awaited_once()


async def should_propagate_the_failure_when_the_cluster_is_unreachable() -> None:
    client = mock_client()
    client.get_commit_position.side_effect = ConnectionError("down")

    with pytest.raises(ConnectionError):
        await KurrentPinger(client).ping()


async def should_report_existence_from_the_current_version_when_checking_a_stream() -> None:
    client = mock_client()
    client.get_current_version.side_effect = [StreamState.NO_STREAM, 4]
    store = KurrentEventStore(client)

    assert not await store.stream_exists("s")
    assert await store.stream_exists("s")


async def should_translate_a_missing_stream_when_reading_events() -> None:
    client = mock_client()
    client.get_stream.side_effect = NotFoundError()

    with pytest.raises(NotFoundException):
        await KurrentEventStore(client).get_stream_events("s")


async def should_derive_the_next_revision_when_appending_with_an_exact_version() -> None:
    client = mock_client()
    client.append_to_stream.return_value = 99

    result = await KurrentEventStore(client).append_events(
        "s", [envelope(1), envelope(2)], ExpectedStreamVersion.exact(4)
    )

    assert result.next_expected_version == 6
    assert result.log_position == 99
    assert client.append_to_stream.await_args.kwargs["current_version"] == 4


async def should_expect_no_stream_when_appending_with_no_stream() -> None:
    client = mock_client()
    client.append_to_stream.return_value = 1

    result = await KurrentEventStore(client).append_events(
        "s", [envelope()], ExpectedStreamVersion.NO_STREAM
    )

    assert result.next_expected_version == 0
    assert client.append_to_stream.await_args.kwargs["current_version"] == StreamState.NO_STREAM


async def should_read_the_revision_back_when_appending_with_any_version() -> None:
    client = mock_client()
    client.append_to_stream.return_value = 1
    client.get_current_version.return_value = 12

    result = await KurrentEventStore(client).append_events("s", [envelope()])

    assert result.next_expected_version == 12
    assert client.append_to_stream.await_args.kwargs["current_version"] == StreamState.ANY


async def should_translate_the_wrong_version_error_when_appending() -> None:
    client = mock_client()
    client.append_to_stream.side_effect = WrongCurrentVersionError(
        expected_version=1, actual_version=3, stream_name="s"
    )

    with pytest.raises(WrongExpectedVersionException) as caught:
        await KurrentEventStore(client).append_events(
            "s", [envelope()], ExpectedStreamVersion.exact(1)
        )

    assert caught.value.stream_id == "s"


async def should_not_call_the_server_when_appending_no_events() -> None:
    client = mock_client()

    result = await KurrentEventStore(client).append_events("s", [], ExpectedStreamVersion.exact(3))

    assert result.next_expected_version == 3
    client.append_to_stream.assert_not_awaited()


async def should_return_none_when_the_checkpoint_stream_does_not_exist() -> None:
    client = mock_client()
    client.get_stream.side_effect = NotFoundError()

    assert await KurrentCheckpointRepository(client).load("orders") is None


async def should_read_the_position_from_the_latest_event_when_loading_a_checkpoint() -> None:
    client = mock_client()
    client.get_stream.return_value = (MagicMock(data=b'{"position": 42}'),)

    assert await KurrentCheckpointRepository(client).load("orders") == 42


async def should_append_to_the_existing_stream_when_storing_a_checkpoint() -> None:
    client = mock_client()

    await KurrentCheckpointRepository(client).store("orders", 5)

    client.set_stream_metadata.assert_not_awaited()
    call = client.append_to_stream.await_args
    assert call.args[0] == "checkpoint_orders"
    assert call.kwargs["events"][0].type == CHECKPOINT_EVENT_TYPE


async def should_cap_the_stream_when_storing_the_first_checkpoint() -> None:
    client = mock_client()
    client.append_to_stream.side_effect = [
        WrongCurrentVersionError(expected_version=-4, actual_version=-1, stream_name="x"),
        None,
    ]

    await KurrentCheckpointRepository(client).store("orders", 5)

    client.set_stream_metadata.assert_awaited_once()
    assert client.append_to_stream.await_count == 2


async def should_connect_and_instrument_when_creating_a_client() -> None:
    options = EventStoreOptions(host="kurrent", enable_tracing=True)
    with (
        patch("platform_persistence_eventstore.client.AsyncKurrentDBClient") as client_type,
        patch("platform_persistence_eventstore.client.enable_tracing") as tracing,
    ):
        client_type.return_value.connect = AsyncMock()

        client = await connect_client(options)

    client_type.assert_called_once_with(uri="esdb://kurrent:2113?tls=false")
    cast("Any", client.connect).assert_awaited_once()
    tracing.assert_called_once()


def should_instrument_only_once_when_tracing_is_enabled_repeatedly() -> None:
    enable_tracing()
    enable_tracing()


class HostProvider(Provider):
    @provide(scope=Scope.REQUEST)
    def storage(self) -> AggregatesDomainEventsRequestStorage:
        return MagicMock()


async def should_wire_the_services_when_the_container_is_built() -> None:
    client = mock_client()
    options = EventStoreOptions(host="kurrent", use_internal_checkpointing=False)
    with patch("platform_persistence_eventstore.di.connect_client", AsyncMock(return_value=client)):
        container = make_async_container(
            CoreProvider(), EventStoreProvider(options=options), HostProvider()
        )
        store = await container.get(EventStore)

        assert store is await container.get(KurrentEventStore)
        assert isinstance(
            await container.get(SubscriptionCheckpointRepository), InMemoryCheckpointRepository
        )
        assert isinstance(
            await container.get(EventStoreSubscriptionToAll), EventStoreSubscriptionToAll
        )
        assert await container.get(ReadProjectionPublisher) is not None
        async with container() as request:
            assert await request.get(AggregateStore) is not None
        await container.close()

    client.close.assert_awaited_once()


async def should_use_kurrent_checkpoints_when_internal_checkpointing_is_on() -> None:
    client = mock_client()
    options = EventStoreOptions(host="kurrent", use_internal_checkpointing=True)
    with patch("platform_persistence_eventstore.di.connect_client", AsyncMock(return_value=client)):
        container = make_async_container(
            CoreProvider(), EventStoreProvider(options=options), HostProvider()
        )

        assert isinstance(
            await container.get(SubscriptionCheckpointRepository), KurrentCheckpointRepository
        )
        await container.close()
