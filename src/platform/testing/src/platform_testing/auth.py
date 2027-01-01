"""A fake identity provider: signs Keycloak-shaped RS256 tokens and publishes the matching JWKS."""

import json
import time
from collections.abc import Mapping
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from platform_security import KeycloakOptions, StaticKeyResolver, TokenValidator
from platform_testing.constants import ADMIN_USER, FakeUser
from platform_testing.http_server import FakeHttpServer

KEY_ID = "platform-testing-key"


class FakeJwtIssuer:
    """Issues tokens a real `TokenValidator` accepts (admin/normal user, like the .NET fakes).

    Two ways to use it:

    * `serve_jwks(server)` publishes the key where the unmodified application fetches it
      (set `KEYCLOAK_SERVER_URL` to the server URL; see `environment`).
    * `validator()` returns a `TokenValidator` with the key built in, for unit tests.
    """

    def __init__(
        self, options: KeycloakOptions | None = None, *, server_url: str = "http://keycloak.test"
    ) -> None:
        self.options = options or KeycloakOptions(
            server_url=server_url, realm="test", audience="test-api", client_id="test-api"
        )
        self._private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    @property
    def jwks(self) -> dict[str, Any]:
        """The public key as a JSON Web Key Set."""
        public = json.loads(RSAAlgorithm.to_jwk(self._private_key.public_key()))
        public.update({"kid": KEY_ID, "use": "sig", "alg": "RS256"})
        return {"keys": [public]}

    def issue(
        self,
        user: FakeUser = ADMIN_USER,
        *,
        expires_in: float = 3600,
        claims: Mapping[str, Any] | None = None,
    ) -> str:
        """Signs an access token for `user`; `claims` add or override members."""
        now = int(time.time())
        payload: dict[str, Any] = {
            "sub": user.user_id,
            "iss": self.options.issuer,
            "aud": self.options.audience,
            "azp": self.options.client_id,
            "iat": now,
            "exp": int(now + expires_in),
            "preferred_username": user.user_name,
            "email": user.email,
            "realm_access": {"roles": [user.role]},
            "scope": "openid profile email",
        }
        payload.update(claims or {})
        return jwt.encode(payload, self._private_key, algorithm="RS256", headers={"kid": KEY_ID})

    def validator(self) -> TokenValidator:
        """A validator that trusts only this issuer's key."""
        return TokenValidator(self.options, StaticKeyResolver(self._private_key.public_key()))

    def serve_jwks(self, server: FakeHttpServer) -> None:
        """Publishes this realm's JWKS on `server` and adopts the server URL as the issuer.

        Call it again after `server.reset()`, which removes the stub.
        """
        self.options = self.options.model_copy(update={"server_url": server.url})
        path = f"/realms/{self.options.realm}/protocol/openid-connect/certs"
        server.stub("GET", path, json=self.jwks)

    def environment(self, server: FakeHttpServer) -> dict[str, str]:
        """Settings that make an application validate tokens against `server`."""
        values = {
            "KEYCLOAK_SERVER_URL": server.url,
            "KEYCLOAK_REALM": self.options.realm,
        }
        if self.options.audience is not None:
            values["KEYCLOAK_AUDIENCE"] = self.options.audience
        if self.options.client_id is not None:
            values["KEYCLOAK_CLIENT_ID"] = self.options.client_id
        return values
