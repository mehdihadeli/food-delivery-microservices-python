"""Validates a locally signed token, checks a role policy, and resolves an API key offline."""

import asyncio
import secrets
from datetime import UTC, datetime, timedelta
from logging import getLogger

import jwt

from platform_core.exceptions import UnAuthorizedException
from platform_security import (
    ApiKey,
    InMemoryApiKeyStore,
    KeycloakOptions,
    RolePolicy,
    StaticKeyResolver,
    TokenValidator,
)
from platform_security.api_key import Roles

logger = getLogger(__name__)

TOKEN_LIFETIME = timedelta(minutes=5)


def _issue_token(options: KeycloakOptions, *, roles: list[str], signing_key: str) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": "customer-42",
        "iss": options.issuer,
        "aud": options.audience,
        "azp": options.client_id,
        "iat": now,
        "exp": now + TOKEN_LIFETIME,
        "preferred_username": "alice",
        "realm_access": {"roles": roles},
        "scope": "orders:read orders:write",
    }
    return jwt.encode(claims, signing_key, algorithm="HS256")


async def _run() -> None:
    secret = secrets.token_urlsafe(32)
    options = KeycloakOptions(
        server_url="http://keycloak.local",
        realm="eshop",
        audience="orders-api",
        client_id="orders-web",
        algorithms=["HS256"],
    )
    validator = TokenValidator(options, key_resolver=StaticKeyResolver(secret))

    token = _issue_token(options, roles=[Roles.CUSTOMER], signing_key=secret)
    principal = await validator.validate(token)
    print(f"token subject={principal.subject} username={principal.username}")  # noqa: T201
    print(f"token roles={sorted(principal.roles)} scopes={sorted(principal.scopes)}")  # noqa: T201

    admin_policy = RolePolicy(name="admins", roles=(Roles.ADMIN,))
    print(f"admin policy satisfied={admin_policy.is_satisfied(principal)}")  # noqa: T201

    forged = _issue_token(options, roles=[Roles.ADMIN], signing_key=secrets.token_urlsafe(32))
    try:
        await validator.validate(forged)
    except UnAuthorizedException as error:
        print(f"forged token rejected: {error}")  # noqa: T201

    partner_key = secrets.token_urlsafe(24)
    store = InMemoryApiKeyStore(
        [
            ApiKey(
                id=1,
                owner="partner-app",
                key=partner_key,
                created=datetime.now(UTC),
                roles=frozenset({Roles.THIRD_PARTY}),
            )
        ]
    )
    api_key = await store.get(partner_key)
    if api_key is not None:
        partner = api_key.to_principal()
        print(f"api key owner={partner.subject} auth={partner.authentication_type}")  # noqa: T201
    print(f"unknown api key resolves to={await store.get('not-a-key')}")  # noqa: T201
    logger.info("Security demo finished")


def run_demo() -> None:
    asyncio.run(_run())
