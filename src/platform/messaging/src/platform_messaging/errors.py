"""Messaging exceptions."""

from platform_core.exceptions import ConflictException


class DuplicateMessageException(ConflictException):
    """The inbox already holds a message with the same id: it was received before."""

    def __init__(self, message_id: object) -> None:
        super().__init__(f"Message '{message_id}' was already received.")
        self.message_id = message_id
