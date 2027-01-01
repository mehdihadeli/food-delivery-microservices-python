"""API-key authentication (hashed, constant-time lookup)."""

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from platform_security.principal import Principal


class Roles:
    CUSTOMER = "Customer"
    ADMIN = "Admin"
    THIRD_PARTY = "Third Party"


@dataclass(frozen=True, slots=True)
class ApiKey:
    id: int
    owner: str
    key: str
    created: datetime
    roles: frozenset[str] = frozenset()

    def to_principal(self) -> Principal:
        return Principal(
            subject=self.owner,
            username=self.owner,
            roles=self.roles,
            authentication_type="ApiKey",
        )


class ApiKeyStore(Protocol):
    async def get(self, provided_key: str) -> ApiKey | None: ...


def _digest(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()


class InMemoryApiKeyStore:
    """Keys are supplied by the caller (never hard-coded) and compared by SHA-256 digest."""

    def __init__(self, keys: Iterable[ApiKey]) -> None:
        self._keys = {_digest(item.key): item for item in keys}

    async def get(self, provided_key: str) -> ApiKey | None:
        return self._keys.get(_digest(provided_key))
