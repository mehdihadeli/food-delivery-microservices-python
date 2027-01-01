"""Observing integration events on the broker (the equivalent of the Wolverine tracked session)."""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Self

import aio_pika
from aio_pika.abc import AbstractIncomingMessage, AbstractRobustConnection

from platform_messaging.addressing import primary_exchange_name, routing_key_of
from platform_testing.constants import DEFAULT_TIMEOUT_SECONDS
from platform_testing.waiting import Observer


@dataclass(frozen=True, slots=True)
class ReceivedMessage:
    """A message the spy saw on the broker."""

    message_type: str
    body: bytes
    headers: Mapping[str, Any]
    message_id: str | None

    def json(self) -> Any:  # noqa: ANN401 - the payload shape is the caller's contract
        return json.loads(self.body)


class MessageSpy:
    """Binds a private queue to the primary exchange of each message type and records arrivals.

    Start it before the action under test: the queue only sees messages published after it is
    bound. Use it as `async with shared.spy_on(ProductCreatedV1) as spy:`.
    """

    def __init__(self, url: str, message_types: Sequence[type]) -> None:
        self._url = url
        self._message_types = tuple(message_types)
        self._connection: AbstractRobustConnection | None = None
        self._observer: Observer[ReceivedMessage] = Observer()

    @property
    def received(self) -> list[ReceivedMessage]:
        return self._observer.items

    def of(self, message_type: type) -> list[ReceivedMessage]:
        name = routing_key_of(message_type)
        return [message for message in self._observer.items if message.message_type == name]

    async def start(self) -> Self:
        connection = await aio_pika.connect_robust(self._url)
        self._connection = connection
        channel = await connection.channel()
        for message_type in self._message_types:
            name = routing_key_of(message_type)
            exchange = await channel.declare_exchange(
                primary_exchange_name(name), aio_pika.ExchangeType.DIRECT, durable=True
            )
            queue = await channel.declare_queue(exclusive=True, auto_delete=True)
            await queue.bind(exchange, routing_key=name)
            await queue.consume(self._on_message, no_ack=True)
        return self

    async def stop(self) -> None:
        if self._connection is not None:
            await self._connection.close()
            self._connection = None

    async def __aenter__(self) -> Self:
        return await self.start()

    async def __aexit__(self, *_: object) -> None:
        await self.stop()

    async def should_receive(
        self,
        message_type: type,
        predicate: Callable[[Any], bool] = lambda _: True,
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,  # noqa: ASYNC109 - a polling budget
    ) -> ReceivedMessage:
        """Waits for a message of `message_type` whose JSON payload satisfies `predicate`.

        Raises:
            TimeoutError: When no such message arrives within `timeout` seconds.
        """
        name = routing_key_of(message_type)
        found = await self._observer.wait_for(
            lambda message: message.message_type == name and predicate(message.json()),
            timeout=timeout,
        )
        return found[0]

    async def should_not_receive(self, message_type: type, *, within: float = 0.5) -> None:
        """Fails if a message of `message_type` arrives during `within` seconds."""
        name = routing_key_of(message_type)
        await self._observer.assert_none(
            lambda message: message.message_type == name, within=within
        )

    async def _on_message(self, message: AbstractIncomingMessage) -> None:
        self._observer.observe(
            ReceivedMessage(
                message_type=message.routing_key or "",
                body=message.body,
                headers=dict(message.headers),
                message_id=message.message_id,
            )
        )
