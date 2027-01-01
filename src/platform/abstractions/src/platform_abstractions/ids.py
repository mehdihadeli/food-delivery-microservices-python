"""Identifier generation contracts."""

from typing import Protocol


class IdGenerator[TId](Protocol):
    def new_id(self) -> TId: ...
