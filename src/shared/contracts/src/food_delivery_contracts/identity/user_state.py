"""State of a user account."""

from enum import StrEnum


class UserState(StrEnum):
    ACTIVE = "active"
    LOCKED = "locked"
