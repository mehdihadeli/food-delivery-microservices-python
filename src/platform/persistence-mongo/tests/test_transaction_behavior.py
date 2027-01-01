"""The mediator behavior wraps only `TxRequest` commands in the unit of work's transaction."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from unittest.mock import AsyncMock

import pytest

from platform_abstractions.commands import Command, TxRequest
from platform_abstractions.persistence import UnitOfWork
from platform_core.mediator import ScopedMediator, register_behaviors, register_handlers
from platform_core.resolver import FactoryResolver
from platform_persistence_mongo.context import MongoDbContext
from platform_persistence_mongo.repository import MongoRepository
from platform_persistence_mongo.transaction_behavior import MongoTransactionBehavior
from platform_persistence_mongo.unit_of_work import MongoUnitOfWork


@dataclass
class Note:
    id: int
    text: str


@dataclass
class SaveNote(Command[str], TxRequest):
    fail: bool = False


@dataclass
class PeekNote(Command[str]):
    pass


class SaveNoteHandler:
    def __init__(self, context: MongoDbContext) -> None:
        self._repository = MongoRepository(context, Note)

    async def handle(self, command: SaveNote) -> str:
        await self._repository.add(Note(id=1, text="hello"))
        if command.fail:
            message = "handler failed"
            raise RuntimeError(message)
        return "saved"


class PeekNoteHandler:
    async def handle(self, command: PeekNote) -> str:
        return "peeked"


def _mediator(unit_of_work: UnitOfWork, context: MongoDbContext) -> ScopedMediator:
    return ScopedMediator(
        FactoryResolver(
            {
                MongoTransactionBehavior: lambda: MongoTransactionBehavior(unit_of_work),
                SaveNoteHandler: lambda: SaveNoteHandler(context),
                PeekNoteHandler: PeekNoteHandler,
            }
        )
    )


async def should_write_in_a_transaction_when_the_request_is_marked_transactional(
    context: MongoDbContext, unit_of_work: MongoUnitOfWork, mongo
) -> None:
    register_handlers(SaveNoteHandler)
    register_behaviors(MongoTransactionBehavior)

    result = await _mediator(unit_of_work, context).send(SaveNote())

    assert result == "saved"
    assert mongo.collection_documents("notes") == [{"_id": 1, "text": "hello"}]
    assert mongo.sessions[0].events == ["start", "commit", "end"]


async def should_write_nothing_when_the_handler_raises_inside_the_transaction(
    context: MongoDbContext, unit_of_work: MongoUnitOfWork, mongo
) -> None:
    register_handlers(SaveNoteHandler)
    register_behaviors(MongoTransactionBehavior)

    with pytest.raises(RuntimeError, match="handler failed"):
        await _mediator(unit_of_work, context).send(SaveNote(fail=True))

    assert mongo.collection_documents("notes") == []


async def should_skip_the_transaction_when_the_request_is_not_marked(
    context: MongoDbContext,
) -> None:
    unit_of_work = AsyncMock(spec=UnitOfWork)
    register_handlers(PeekNoteHandler)
    register_behaviors(MongoTransactionBehavior)

    result = await _mediator(unit_of_work, context).send(PeekNote())

    assert result == "peeked"
    unit_of_work.execute_transactional.assert_not_awaited()


async def should_delegate_to_the_unit_of_work_when_the_behavior_handles_a_request() -> None:
    unit_of_work = AsyncMock(spec=UnitOfWork)

    async def run(action: Callable[[], Awaitable[str]]) -> str:
        return await action()

    unit_of_work.execute_transactional.side_effect = run
    behavior = MongoTransactionBehavior(unit_of_work)

    async def call_next() -> str:
        return "inner"

    assert await behavior.handle(SaveNote(), call_next) == "inner"
    unit_of_work.execute_transactional.assert_awaited_once()
