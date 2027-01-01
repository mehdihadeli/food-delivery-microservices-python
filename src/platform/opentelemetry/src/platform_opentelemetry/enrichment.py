"""Log enrichment: adds machine name and the current user id to every log record."""

import logging
import socket
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar

_user_id: ContextVar[str | None] = ContextVar("platform_user_id", default=None)


def current_user_id() -> str | None:
    return _user_id.get()


@contextmanager
def use_user_id(user_id: str | None) -> Generator[None]:
    """Binds the authenticated user for logs written inside the block."""
    token = _user_id.set(user_id)
    try:
        yield
    finally:
        _user_id.reset(token)


class ApplicationLogEnricher(logging.Filter):
    """Equivalent of the .NET ``ApplicationEnricher``: ``MachineName`` and ``UserId`` attributes.

    ``UserId`` is only added while a user is bound, matching the HttpContext check in .NET. The
    OpenTelemetry logging handler exports non-standard record attributes as log attributes.
    """

    def __init__(self, machine_name: str | None = None) -> None:
        super().__init__()
        self._machine_name = machine_name or socket.gethostname()

    def filter(self, record: logging.LogRecord) -> bool:
        record.MachineName = self._machine_name
        user_id = _user_id.get()
        if user_id is not None:
            record.UserId = user_id
        return True
