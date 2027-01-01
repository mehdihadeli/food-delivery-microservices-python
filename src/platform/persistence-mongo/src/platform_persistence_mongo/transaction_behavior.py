"""Mediator behavior that wraps `TxRequest` commands in a transaction."""

from collections.abc import Awaitable, Callable
from logging import getLogger
from typing import Any

from platform_abstractions.commands import TxRequest
from platform_abstractions.persistence import UnitOfWork
from platform_core.behaviors import request_kind

logger = getLogger(__name__)


class MongoTransactionBehavior:
    """Runs requests marked `TxRequest` in one transaction: the `MongoTxBehavior` counterpart.

    The unit of work publishes the domain events raised by the handler, writes the queued
    changes and commits, or rolls back when the handler or an event handler raises. Register it
    with `register_behaviors(...)`; mediatr applies it only to requests deriving from `TxRequest`.
    """

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, request: TxRequest, call_next: Callable[[], Awaitable[Any]]) -> Any:  # noqa: ANN401
        name = type(request).__name__
        logger.info("Running %s %s in a transaction", request_kind(request), name)
        result = await self._unit_of_work.execute_transactional(call_next)
        logger.info("Transaction for %s completed", name)
        return result
