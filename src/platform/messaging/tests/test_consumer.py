from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest

from platform_core.events import DomainNotificationEventWrapper
from platform_core.messages import ContextVarMessageMetadataAccessor, MessageEnvelopeFactory
from platform_core.type_mapper import TypeMapper
from platform_messaging.constants import WRAPPED_TYPE_HEADER
from platform_messaging.consumer import MessageConsumer, MessageScope
from platform_messaging.errors import DuplicateMessageException
from platform_messaging.options import MessagingOptions
from platform_messaging.wire import WireCodec, WireMessage


@dataclass(frozen=True)
class ConsumedInvoicePaid:
    invoice_id: int


@dataclass(frozen=True)
class ConsumedRunPayroll:
    month: int


@dataclass(frozen=True)
class ConsumedPayrollDone:
    month: int


class Harness:
    def __init__(self, codec: WireCodec, options: MessagingOptions) -> None:
        self.persistence = AsyncMock()
        self.event_bus = AsyncMock()
        self.command_bus = AsyncMock()
        self.commit = AsyncMock()
        self.accessor = ContextVarMessageMetadataAccessor()
        self.opened = 0
        scope = MessageScope(
            persistence=cast("Any", self.persistence),
            event_bus=cast("Any", self.event_bus),
            command_bus=cast("Any", self.command_bus),
            commit=self.commit,
        )

        @asynccontextmanager
        async def factory() -> AsyncGenerator[MessageScope]:
            self.opened += 1
            yield scope

        self.consumer = MessageConsumer(
            codec=codec,
            scope_factory=factory,
            metadata_accessor=self.accessor,
            options=options,
        )


@pytest.fixture
def harness(codec: WireCodec, messaging_options: MessagingOptions) -> Harness:
    return Harness(codec, messaging_options)


def _wire(
    codec: WireCodec,
    type_mapper: TypeMapper,
    message: object,
    envelope_factory: MessageEnvelopeFactory,
) -> WireMessage:
    type_mapper.register(type(message))
    return codec.encode(envelope_factory.create(message))


async def should_publish_record_and_commit_when_receiving_an_external_event(
    harness: Harness, codec: WireCodec
) -> None:
    wire = WireMessage(body=b'{"invoice_id": 4}')

    await harness.consumer.handle_external(wire, ConsumedInvoicePaid)

    harness.persistence.add_received_message.assert_awaited_once()
    harness.event_bus.publish.assert_awaited_once_with(ConsumedInvoicePaid(invoice_id=4))
    harness.commit.assert_awaited_once()


async def should_skip_the_message_when_the_inbox_reports_a_duplicate(harness: Harness) -> None:
    harness.persistence.add_received_message.side_effect = DuplicateMessageException("m-1")

    await harness.consumer.handle_external(
        WireMessage(body=b'{"invoice_id": 4}'), ConsumedInvoicePaid
    )

    harness.event_bus.publish.assert_not_awaited()
    harness.commit.assert_not_awaited()


async def should_not_touch_the_inbox_when_it_is_disabled(codec: WireCodec) -> None:
    harness = Harness(codec, MessagingOptions(inbox_enabled=False))

    await harness.consumer.handle_external(
        WireMessage(body=b'{"invoice_id": 4}'), ConsumedInvoicePaid
    )

    harness.persistence.add_received_message.assert_not_awaited()
    harness.event_bus.publish.assert_awaited_once()


async def should_drop_the_message_when_the_payload_cannot_be_decoded(harness: Harness) -> None:
    await harness.consumer.handle_external(
        WireMessage(body=b'{"invoice_id": "x"}'), ConsumedInvoicePaid
    )

    assert harness.opened == 0
    harness.commit.assert_not_awaited()


async def should_not_commit_when_a_handler_fails(harness: Harness) -> None:
    harness.event_bus.publish.side_effect = RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        await harness.consumer.handle_external(
            WireMessage(body=b'{"invoice_id": 4}'), ConsumedInvoicePaid
        )

    harness.commit.assert_not_awaited()


async def should_expose_the_correlation_id_while_handlers_run(harness: Harness) -> None:
    seen: list[object] = []

    async def capture(_event: object) -> None:
        seen.append(harness.accessor.get_correlation_id())

    harness.event_bus.publish.side_effect = capture
    wire = WireMessage(
        body=b'{"invoice_id": 4}',
        headers={"correlation-id": "00000000-0000-0000-0000-000000000009"},
    )

    await harness.consumer.handle_external(wire, ConsumedInvoicePaid)

    assert str(seen[0]) == "00000000-0000-0000-0000-000000000009"
    assert harness.accessor.get_correlation_id() is None


async def should_send_the_command_when_running_an_internal_message(
    harness: Harness,
    codec: WireCodec,
    type_mapper: TypeMapper,
    envelope_factory: MessageEnvelopeFactory,
) -> None:
    wire = _wire(codec, type_mapper, ConsumedRunPayroll(month=3), envelope_factory)

    await harness.consumer.handle_internal(wire)

    harness.command_bus.send.assert_awaited_once_with(ConsumedRunPayroll(month=3))
    harness.commit.assert_awaited_once()


async def should_publish_the_plain_message_when_the_notification_is_not_wrapped(
    harness: Harness,
    codec: WireCodec,
    type_mapper: TypeMapper,
    envelope_factory: MessageEnvelopeFactory,
) -> None:
    wire = _wire(codec, type_mapper, ConsumedPayrollDone(month=3), envelope_factory)

    await harness.consumer.handle_notification(wire)

    harness.event_bus.publish.assert_awaited_once_with(ConsumedPayrollDone(month=3))


async def should_rebuild_the_wrapper_when_the_notification_header_is_present(
    harness: Harness,
    codec: WireCodec,
    type_mapper: TypeMapper,
    envelope_factory: MessageEnvelopeFactory,
) -> None:
    wire = _wire(codec, type_mapper, ConsumedPayrollDone(month=3), envelope_factory)
    wrapped = WireMessage(
        body=wire.body,
        headers={**wire.headers, WRAPPED_TYPE_HEADER: "wrapper"},
    )

    await harness.consumer.handle_notification(wrapped)

    (published,) = harness.event_bus.publish.await_args.args
    assert isinstance(published, DomainNotificationEventWrapper)
    assert published.domain_event == ConsumedPayrollDone(month=3)
