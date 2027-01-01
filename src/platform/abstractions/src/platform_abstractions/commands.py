"""Command contracts. Requests are plain classes so mediatr can match behaviors by subclass."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID, uuid4


class Command[TResponse = None]:
    """A request that changes state and returns `TResponse`."""


class TxRequest:
    """Marker: run the request inside a database transaction (see the persistence packages)."""


@dataclass(frozen=True, kw_only=True)
class InternalCommand(Command[None]):
    """A command scheduled by the application itself, typically through the outbox."""

    command_id: UUID = field(default_factory=uuid4)
    created: datetime = field(default_factory=lambda: datetime.now(UTC))


class CommandBus(Protocol):
    async def send[TResponse](self, command: Command[TResponse]) -> TResponse: ...


class InternalCommandMapper(ABC):
    """Maps a domain event to commands that must run later (for example from the outbox)."""

    @abstractmethod
    def map_to_internal_command(self, domain_event: object) -> InternalCommand | None: ...
