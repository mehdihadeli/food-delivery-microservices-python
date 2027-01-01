"""Authorization policies and FastAPI dependencies (roles, scopes, claims, API keys)."""

from collections.abc import Awaitable, Callable, Iterable, Mapping
from contextvars import ContextVar
from dataclasses import dataclass, field
from logging import getLogger
from typing import Annotated, Protocol

from fastapi import Depends, FastAPI, Request
from fastapi.security import HTTPBearer

from platform_core.exceptions import ForbiddenException, UnAuthorizedException
from platform_security.api_key import ApiKeyStore, Roles
from platform_security.options import ApiKeyOptions
from platform_security.principal import Principal
from platform_security.tokens import TokenValidator

logger = getLogger(__name__)

FORBIDDEN_MESSAGE = "You are not authorized to access this resource."
_bearer = HTTPBearer(auto_error=False)
_current_principal: ContextVar[Principal | None] = ContextVar(
    "platform_security_principal", default=None
)


class Policy(Protocol):
    @property
    def name(self) -> str: ...

    def is_satisfied(self, principal: Principal) -> bool: ...


@dataclass(frozen=True, slots=True)
class RolePolicy:
    """Satisfied when the principal has any of ``roles``."""

    name: str
    roles: tuple[str, ...]

    def is_satisfied(self, principal: Principal) -> bool:
        return any(principal.is_in_role(role) for role in self.roles)


@dataclass(frozen=True, slots=True)
class ClaimPolicy:
    """Satisfied when every claim is present (and equals its value when one is given)."""

    name: str
    claims: Mapping[str, str | None]

    def is_satisfied(self, principal: Principal) -> bool:
        return all(principal.has_claim(key, value) for key, value in self.claims.items())


@dataclass
class AuthorizationPolicies:
    _policies: dict[str, Policy] = field(default_factory=dict)

    def add(self, policy: Policy) -> None:
        self._policies[policy.name] = policy

    def get(self, name: str) -> Policy:
        try:
            return self._policies[name]
        except KeyError:
            message = f"Authorization policy '{name}' is not registered."
            raise LookupError(message) from None


@dataclass
class SecurityServices:
    """What the dependencies need; stored on ``app.state.security``."""

    validator: TokenValidator | None = None
    api_keys: ApiKeyStore | None = None
    api_key_options: ApiKeyOptions = field(default_factory=ApiKeyOptions)
    policies: AuthorizationPolicies = field(default_factory=AuthorizationPolicies)


class SecurityContextAccessor:
    """Reads the caller of the current request (``ISecurityContextAccessor``)."""

    @property
    def principal(self) -> Principal | None:
        return _current_principal.get()

    @property
    def user_id(self) -> str | None:
        return self.principal.subject if self.principal else None

    @property
    def role(self) -> str | None:
        return self.principal.role if self.principal else None

    @property
    def jwt_token(self) -> str | None:
        return self.principal.token if self.principal else None

    @property
    def is_authenticated(self) -> bool:
        return self.principal is not None


def add_security(
    app: FastAPI,
    *,
    validator: TokenValidator | None = None,
    api_keys: ApiKeyStore | None = None,
    api_key_options: ApiKeyOptions | None = None,
    policies: Iterable[Policy] = (),
) -> SecurityServices:
    """Registers the security services on ``app.state`` and returns them."""
    services = SecurityServices(
        validator=validator,
        api_keys=api_keys,
        api_key_options=api_key_options or ApiKeyOptions(),
    )
    for policy in policies:
        services.policies.add(policy)
    app.state.security = services
    return services


def _services(request: Request) -> SecurityServices:
    services: SecurityServices | None = getattr(request.app.state, "security", None)
    if services is None:
        message = "Security is not configured; call add_security(app, ...)."
        raise RuntimeError(message)
    return services


def _provided_api_key(request: Request, options: ApiKeyOptions) -> str | None:
    value = request.headers.get(options.header_name)
    if not value and options.allow_query:
        value = request.query_params.get(options.header_name)
    return value.strip() if value and value.strip() else None


async def authenticate(
    request: Request,
    credentials: Annotated[object, Depends(_bearer)],
) -> Principal | None:
    """Bearer token first, then API key. Returns None for anonymous callers."""
    services = _services(request)
    principal: Principal | None = None
    token = getattr(credentials, "credentials", None)
    if token and services.validator is not None:
        principal = await services.validator.validate(token)
    elif services.api_keys is not None:
        provided = _provided_api_key(request, services.api_key_options)
        if provided:
            api_key = await services.api_keys.get(provided)
            principal = api_key.to_principal() if api_key else None
    _current_principal.set(principal)
    request.state.principal = principal
    return principal


async def require_principal(
    principal: Annotated[Principal | None, Depends(authenticate)],
) -> Principal:
    if principal is None:
        message = "Authentication is required."
        raise UnAuthorizedException(message)
    return principal


CurrentPrincipal = Annotated[Principal, Depends(require_principal)]


def require_roles(*roles: str) -> Callable[..., Awaitable[Principal]]:
    """Dependency: the caller must have at least one of ``roles``."""

    async def dependency(principal: CurrentPrincipal) -> Principal:
        if not any(principal.is_in_role(role) for role in roles):
            raise ForbiddenException(FORBIDDEN_MESSAGE)
        return principal

    return dependency


def require_scopes(*scopes: str) -> Callable[..., Awaitable[Principal]]:
    """Dependency: the token must carry every scope."""

    async def dependency(principal: CurrentPrincipal) -> Principal:
        if not all(principal.has_scope(scope) for scope in scopes):
            raise ForbiddenException(FORBIDDEN_MESSAGE)
        return principal

    return dependency


def require_policy(name: str) -> Callable[..., Awaitable[Principal]]:
    """Dependency: a registered role or claim policy must be satisfied."""

    async def dependency(request: Request, principal: CurrentPrincipal) -> Principal:
        if not _services(request).policies.get(name).is_satisfied(principal):
            raise ForbiddenException(FORBIDDEN_MESSAGE)
        return principal

    return dependency


class Policies:
    ONLY_CUSTOMERS = "OnlyCustomers"
    ONLY_ADMINS = "OnlyAdmins"
    ONLY_THIRD_PARTIES = "OnlyThirdParties"


def default_api_key_policies() -> list[Policy]:
    return [
        RolePolicy(Policies.ONLY_CUSTOMERS, (Roles.CUSTOMER,)),
        RolePolicy(Policies.ONLY_ADMINS, (Roles.ADMIN,)),
        RolePolicy(Policies.ONLY_THIRD_PARTIES, (Roles.THIRD_PARTY,)),
    ]
