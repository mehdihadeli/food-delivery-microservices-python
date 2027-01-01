"""The authenticated caller, built from Keycloak token claims or an API key."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Principal:
    subject: str
    username: str | None = None
    email: str | None = None
    name: str | None = None
    roles: frozenset[str] = frozenset()
    scopes: frozenset[str] = frozenset()
    claims: Mapping[str, Any] = field(default_factory=dict)
    token: str | None = None
    authentication_type: str = "Bearer"

    @property
    def role(self) -> str | None:
        """First role (sorted), as ``SecurityContextAccessor.Role`` returns one."""
        return min(self.roles) if self.roles else None

    def is_in_role(self, role: str) -> bool:
        return role in self.roles

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes

    def has_claim(self, claim_type: str, value: str | None = None) -> bool:
        if claim_type not in self.claims:
            return False
        if value is None:
            return True
        claim = self.claims[claim_type]
        if isinstance(claim, list):
            return value in (str(item) for item in claim)
        return str(claim) == value


def principal_from_claims(
    claims: Mapping[str, Any], *, client_id: str | None = None, token: str | None = None
) -> Principal:
    """Maps Keycloak claims: realm roles, client roles and the space-separated ``scope``."""
    roles: set[str] = set(claims.get("realm_access", {}).get("roles", []))
    if client_id:
        roles.update(claims.get("resource_access", {}).get(client_id, {}).get("roles", []))
    scopes = frozenset(str(claims.get("scope", "")).split())
    return Principal(
        subject=str(claims["sub"]),
        username=claims.get("preferred_username"),
        email=claims.get("email"),
        name=claims.get("name"),
        roles=frozenset(roles),
        scopes=scopes,
        claims=dict(claims),
        token=token,
    )
