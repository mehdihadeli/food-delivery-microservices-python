"""Runs against a real KurrentDB started with Docker; skipped without it."""

import asyncio
import time
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from logging import getLogger
from uuid import UUID, uuid4

import pytest
from kurrentdbclient import AsyncKurrentDBClient
from testcontainers.core.container import DockerContainer

from platform_abstractions.messages import StreamEventEnvelope, StreamEventMetadata
from platform_abstractions.persistence import ExpectedStreamVersion
from platform_core.domain.aggregate import EventSourcedAggregate, applies
from platform_core.domain_events import AggregatesDomainEventsStorage
from platform_core.events import DomainEventBase
from platform_core.exceptions import NotFoundException
from platform_core.type_mapper import default_type_mapper
from platform_persistence_eventstore.aggregate_store import EventStoreAggregateStore
from platform_persistence_eventstore.checkpoints import KurrentCheckpointRepository
from platform_persistence_eventstore.errors import WrongExpectedVersionException
from platform_persistence_eventstore.event_store import KurrentEventStore

pytestmark = pytest.mark.integration

IMAGE = "docker.kurrent.io/kurrent-latest/kurrentdb:latest"
STARTUP_SECONDS = 90

logger = getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class WalletCreated(DomainEventBase):
    wallet_id: UUID


@dataclass(frozen=True, kw_only=True)
class CoinAdded(DomainEventBase):
    coins: int


default_type_mapper.register_all([WalletCreated, CoinAdded])


class Wallet(EventSourcedAggregate[UUID]):
    coins: int = 0

    @classmethod
    def create(cls, wallet_id: UUID) -> "Wallet":
        wallet = cls()
        wallet.apply_event(WalletCreated(wallet_id=wallet_id))
        return wallet

    def add(self, coins: int) -> None:
        self.apply_event(CoinAdded(coins=coins))

    @applies(WalletCreated)
    def _on_created(self, event: WalletCreated) -> None:
        self.id = event.wallet_id

    @applies(CoinAdded)
    def _on_added(self, event: CoinAdded) -> None:
        self.coins += event.coins


def coin(coins: int) -> StreamEventEnvelope[object]:
    event = CoinAdded(coins=coins)
    return StreamEventEnvelope(
        data=event, metadata=StreamEventMetadata(event_id=str(event.event_id), stream_position=0)
    )


def _remove_container(container: DockerContainer) -> None:
    """Force-stops the container and deletes its volumes. Runs on startup failure and teardown."""
    try:
        container.stop(force=True, delete_volume=True)
    except Exception as error:  # noqa: BLE001 - removal is best effort; Ryuk is the backstop
        logger.warning("Could not remove KurrentDB test container: %s", error)


@pytest.fixture(scope="session")
def kurrent_uri() -> Iterator[str]:
    """One KurrentDB container per test run; skips the test when Docker is unavailable."""
    container = (
        DockerContainer(IMAGE)
        .with_exposed_ports(2113)
        .with_command("--insecure --run-projections=All --mem-db")
    )
    try:
        container.start()
    except Exception as error:  # noqa: BLE001 - any startup failure means no usable Docker
        _remove_container(container)
        pytest.skip(f"Docker is not available: {error}")
    try:
        yield (
            f"esdb://{container.get_container_host_ip()}:"
            f"{container.get_exposed_port(2113)}?tls=false"
        )
    finally:
        _remove_container(container)


@pytest.fixture
async def client(kurrent_uri: str) -> AsyncIterator[AsyncKurrentDBClient]:
    deadline = time.monotonic() + STARTUP_SECONDS
    while True:
        connected = AsyncKurrentDBClient(uri=kurrent_uri)
        try:
            await connected.connect()
            await connected.get_commit_position()
            break
        except Exception as error:  # noqa: BLE001 - the server is still starting
            await connected.close()
            if time.monotonic() > deadline:
                pytest.skip(f"KurrentDB did not become ready: {error}")
            await asyncio.sleep(1)
    yield connected
    await connected.close()


async def should_append_and_read_events_when_running_on_kurrentdb(
    client: AsyncKurrentDBClient,
) -> None:
    store = KurrentEventStore(client)
    stream = f"coins-{uuid4()}"

    result = await store.append_events(stream, [coin(1), coin(2)], ExpectedStreamVersion.NO_STREAM)
    envelopes = await store.get_stream_events(stream)

    assert result.next_expected_version == 1
    assert await store.stream_exists(stream)
    assert [cast_coins(envelope) for envelope in envelopes] == [1, 2]
    assert [envelope.metadata.stream_position for envelope in envelopes] == [0, 1]


def cast_coins(envelope: StreamEventEnvelope[object]) -> int:
    assert isinstance(envelope.data, CoinAdded)
    return envelope.data.coins


async def should_reject_a_stale_revision_when_running_on_kurrentdb(
    client: AsyncKurrentDBClient,
) -> None:
    store = KurrentEventStore(client)
    stream = f"coins-{uuid4()}"
    await store.append_events(stream, [coin(1), coin(2)])

    with pytest.raises(WrongExpectedVersionException):
        await store.append_events(stream, [coin(3)], ExpectedStreamVersion.exact(0))


async def should_raise_not_found_when_the_stream_is_missing_on_kurrentdb(
    client: AsyncKurrentDBClient,
) -> None:
    store = KurrentEventStore(client)

    with pytest.raises(NotFoundException):
        await store.get_stream_events(f"coins-{uuid4()}")
    assert not await store.stream_exists(f"coins-{uuid4()}")


async def should_round_trip_an_aggregate_when_running_on_kurrentdb(
    client: AsyncKurrentDBClient,
) -> None:
    aggregates = EventStoreAggregateStore(
        KurrentEventStore(client), AggregatesDomainEventsStorage()
    )
    wallet = Wallet.create(uuid4())
    wallet.add(5)
    await aggregates.store(wallet)

    loaded = await aggregates.get(Wallet, wallet.id)

    assert loaded is not None
    assert loaded.coins == 5
    loaded.add(1)
    await aggregates.store(loaded)
    reloaded = await aggregates.get(Wallet, wallet.id)
    assert reloaded is not None
    assert reloaded.coins == 6


async def should_keep_only_the_latest_checkpoint_when_running_on_kurrentdb(
    client: AsyncKurrentDBClient,
) -> None:
    checkpoints = KurrentCheckpointRepository(client)
    subscription_id = f"sub-{uuid4().hex}"
    assert await checkpoints.load(subscription_id) is None

    await checkpoints.store(subscription_id, 10)
    await checkpoints.store(subscription_id, 20)

    assert await checkpoints.load(subscription_id) == 20


async def should_skip_the_inclusive_start_position_when_resuming_a_subscription(
    client: AsyncKurrentDBClient,
) -> None:
    store = KurrentEventStore(client)
    stream = f"coins-{uuid4()}"
    first = await store.append_events(stream, [coin(1)])
    assert first.log_position is not None
    await store.append_events(stream, [coin(2)])
    received: list[int] = []

    async with asyncio.timeout(30):
        async for recorded in store.subscribe_all(after_position=first.log_position):
            if recorded.stream_name == stream:
                received.append(recorded.stream_position)
                break

    assert received == [1]
