from datetime import UTC, datetime
from uuid import uuid4

import pytest

from platform_abstractions.messages import MessageHeaders, MessageMetadata, iter_headers
from platform_abstractions.persistence import ExpectedStreamVersion


def should_emit_required_headers_when_metadata_has_no_ids() -> None:
    message_id = uuid4()
    created = datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC)
    metadata = MessageMetadata(
        message_id=message_id, name="order_created", type="orders", created=created
    )

    headers = dict(iter_headers(metadata))

    assert headers == {
        MessageHeaders.MESSAGE_ID: str(message_id),
        MessageHeaders.MESSAGE_TYPE: "orders",
        MessageHeaders.MESSAGE_NAME: "order_created",
        MessageHeaders.CREATED: created.isoformat(),
    }


def should_emit_ids_and_custom_headers_when_metadata_carries_them() -> None:
    correlation_id = uuid4()
    causation_id = uuid4()
    metadata = MessageMetadata(
        message_id=uuid4(),
        name="n",
        type="t",
        correlation_id=correlation_id,
        causation_id=causation_id,
        headers={"tenant": "acme"},
    )

    headers = dict(iter_headers(metadata))

    assert headers[MessageHeaders.CORRELATION_ID] == str(correlation_id)
    assert headers[MessageHeaders.CAUSATION_ID] == str(causation_id)
    assert headers["tenant"] == "acme"


def should_expose_sentinels_when_using_expected_stream_version() -> None:
    assert ExpectedStreamVersion.NO_STREAM.value == -1
    assert ExpectedStreamVersion.ANY.value == -2
    assert ExpectedStreamVersion.exact(4).value == 4


def should_reject_negative_revision_when_building_exact_version() -> None:
    with pytest.raises(ValueError, match="revision"):
        ExpectedStreamVersion.exact(-1)
