"""Validation of Keycloak-issued JWT access tokens (RS256 via the realm JWKS)."""

import asyncio
from collections.abc import Sequence
from logging import getLogger
from typing import Any, Protocol

import jwt
from jwt import PyJWKClient

from platform_core.exceptions import UnAuthorizedException
from platform_security.options import KeycloakOptions
from platform_security.principal import Principal, principal_from_claims

logger = getLogger(__name__)


class SigningKeyResolver(Protocol):
    async def get_key(self, token: str) -> Any: ...  # noqa: ANN401


class JwksKeyResolver:
    """Resolves the signing key from the realm JWKS (cached, fetched off the event loop)."""

    def __init__(self, options: KeycloakOptions) -> None:
        self._client = PyJWKClient(
            options.jwks_url,
            cache_jwk_set=True,
            lifespan=options.jwks_cache_seconds,
            timeout=options.http_timeout_seconds,
        )

    async def get_key(self, token: str) -> Any:  # noqa: ANN401
        signing_key = await asyncio.to_thread(self._client.get_signing_key_from_jwt, token)
        return signing_key.key


class StaticKeyResolver:
    """Fixed key (tests, or HMAC-signed internal tokens)."""

    def __init__(self, key: Any) -> None:  # noqa: ANN401 - PEM text, bytes or key object
        self._key = key

    async def get_key(self, token: str) -> Any:  # noqa: ANN401, ARG002
        return self._key


class TokenValidator:
    """Verifies signature, issuer, audience and lifetime; maps claims to a Principal."""

    def __init__(
        self, options: KeycloakOptions, key_resolver: SigningKeyResolver | None = None
    ) -> None:
        self._options = options
        self._resolver = key_resolver or JwksKeyResolver(options)

    async def validate(self, token: str, *, verify_lifetime: bool = True) -> Principal:
        if not token.strip():
            message = "The token is empty."
            raise UnAuthorizedException(message)
        try:
            key = await self._resolver.get_key(token)
            claims = jwt.decode(
                token,
                key,
                algorithms=self._algorithms(),
                audience=self._options.audience,
                issuer=self._options.issuer,
                leeway=self._options.leeway_seconds,
                options={
                    "require": ["exp", "iss", "sub"],
                    "verify_aud": self._options.audience is not None,
                    "verify_exp": verify_lifetime,
                },
            )
        except jwt.ExpiredSignatureError as error:
            message = "The Token is expired."
            raise UnAuthorizedException(message, cause=error) from error
        except jwt.PyJWTError as error:
            logger.warning("Token validation failed: %s", error)
            message = "The token is invalid."
            raise UnAuthorizedException(message, cause=error) from error
        return principal_from_claims(claims, client_id=self._options.client_id, token=token)

    def _algorithms(self) -> Sequence[str]:
        # "none" must never be accepted, whatever the configuration says.
        return [alg for alg in self._options.algorithms if alg.lower() != "none"]
