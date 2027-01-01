from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from platform_abstractions.commands import Command, TxRequest
from platform_abstractions.persistence import UnitOfWork
from platform_core.mediator import ScopedMediator, register_behaviors, register_handlers
from platform_core.resolver import FactoryResolver
from platform_persistence_postgres.transaction_behavior import TransactionBehavior
from platform_persistence_postgres.unit_of_work import SqlAlchemyUnitOfWork


@dataclass
class Save(Command[str], TxRequest):
    fail: bool = False


@dataclass
class Peek(Command[str]):
    pass


class SaveHandler:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def handle(self, command: Save) -> str:
        await self._session.execute(text("create table if not exists probe (id integer)"))
        await self._session.execute(text("insert into probe (id) values (1)"))
        if command.fail:
            message = "handler failed"
            raise RuntimeError(message)
        return "saved"


class PeekHandler:
    async def handle(self, command: Peek) -> str:
        return "peeked"


def _mediator(unit_of_work: UnitOfWork, session: AsyncSession) -> ScopedMediator:
    return ScopedMediator(
        FactoryResolver(
            {
                TransactionBehavior: lambda: TransactionBehavior(unit_of_work),
                SaveHandler: lambda: SaveHandler(session),
            }
        )
    )


async def should_run_handler_in_transaction_when_request_is_marked_transactional(
    session: AsyncSession,
    unit_of_work: SqlAlchemyUnitOfWork,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    register_handlers(SaveHandler)
    register_behaviors(TransactionBehavior)

    result = await _mediator(unit_of_work, session).send(Save())

    assert result == "saved"
    async with session_factory() as other:
        assert (await other.execute(text("select count(*) from probe"))).scalar_one() == 1


async def should_roll_back_when_handler_raises_inside_transaction(
    session: AsyncSession,
    unit_of_work: SqlAlchemyUnitOfWork,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    register_handlers(SaveHandler)
    register_behaviors(TransactionBehavior)

    with pytest.raises(RuntimeError, match="handler failed"):
        await _mediator(unit_of_work, session).send(Save(fail=True))

    async with session_factory() as other:
        tables = (await other.execute(text("select name from sqlite_master"))).scalars().all()
        assert (
            "probe" not in tables
            or (await other.execute(text("select count(*) from probe"))).scalar_one() == 0
        )


async def should_skip_transaction_when_request_is_not_marked(session: AsyncSession) -> None:
    unit_of_work = AsyncMock(spec=UnitOfWork)
    register_handlers(PeekHandler)
    register_behaviors(TransactionBehavior)

    result = await _mediator(unit_of_work, session).send(Peek())

    assert result == "peeked"
    unit_of_work.execute_transactional.assert_not_awaited()


async def should_delegate_to_unit_of_work_when_behavior_handles_request() -> None:
    unit_of_work = AsyncMock(spec=UnitOfWork)

    async def run(action: Callable[[], Awaitable[str]]) -> str:
        return await action()

    unit_of_work.execute_transactional.side_effect = run
    behavior = TransactionBehavior(unit_of_work)

    async def call_next() -> str:
        return "inner"

    assert await behavior.handle(Save(), call_next) == "inner"
    unit_of_work.execute_transactional.assert_awaited_once()
