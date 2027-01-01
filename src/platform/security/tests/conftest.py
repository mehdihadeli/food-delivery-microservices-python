import time
from collections.abc import Callable
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from platform_security import KeycloakOptions

ISSUER_BASE = "http://keycloak.test"


@pytest.fixture(scope="session")
def rsa_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="session")
def other_rsa_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="session")
def public_pem(rsa_key: rsa.RSAPrivateKey) -> bytes:
    return rsa_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )


@pytest.fixture
def options() -> KeycloakOptions:
    return KeycloakOptions(
        server_url=ISSUER_BASE, realm="shop", audience="shop-api", client_id="shop-api"
    )


@pytest.fixture
def make_token(rsa_key: rsa.RSAPrivateKey, options: KeycloakOptions) -> Callable[..., str]:
    def factory(
        *,
        key: rsa.RSAPrivateKey | None = None,
        expires_in: int = 300,
        **overrides: Any,
    ) -> str:
        now = int(time.time())
        claims: dict[str, Any] = {
            "sub": "user-1",
            "iss": options.issuer,
            "aud": "shop-api",
            "iat": now,
            "exp": now + expires_in,
            "preferred_username": "alice",
            "email": "alice@example.test",
            "name": "Alice",
            "scope": "openid shop.read",
            "realm_access": {"roles": ["customer"]},
            "resource_access": {"shop-api": {"roles": ["admin"]}},
        }
        claims.update(overrides)
        return jwt.encode(claims, key or rsa_key, algorithm="RS256", headers={"kid": "k1"})

    return factory
