"""Thin async client for the Keycloak OpenID Connect endpoints."""

from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict

from platform_core.exceptions import IdentityException
from platform_security.options import KeycloakOptions


class TokenResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    access_token: str
    expires_in: int
    token_type: str = "Bearer"  # noqa: S105 - token kind, not a secret
    refresh_token: str | None = None
    scope: str | None = None


class KeycloakClient:
    """Client-credentials, refresh, userinfo, introspection and discovery calls."""

    def __init__(self, options: KeycloakOptions, http: httpx.AsyncClient) -> None:
        self._options = options
        self._http = http

    async def client_credentials(self, scopes: list[str] | None = None) -> TokenResponse:
        data = {"grant_type": "client_credentials", **self._client_auth()}
        if scopes:
            data["scope"] = " ".join(scopes)
        return TokenResponse.model_validate(await self._post(self._options.token_url, data))

    async def refresh(self, refresh_token: str) -> TokenResponse:
        data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            **self._client_auth(),
        }
        return TokenResponse.model_validate(await self._post(self._options.token_url, data))

    async def introspect(self, token: str) -> dict[str, Any]:
        data = {"token": token, **self._client_auth()}
        return await self._post(self._options.introspection_url, data)

    async def userinfo(self, access_token: str) -> dict[str, Any]:
        response = await self._http.get(
            self._options.userinfo_url, headers={"Authorization": f"Bearer {access_token}"}
        )
        return self._json(response)

    async def discovery(self) -> dict[str, Any]:
        return self._json(await self._http.get(self._options.discovery_url))

    def _client_auth(self) -> dict[str, str]:
        auth: dict[str, str] = {}
        if self._options.client_id:
            auth["client_id"] = self._options.client_id
        if self._options.client_secret:
            auth["client_secret"] = self._options.client_secret.get_secret_value()
        return auth

    async def _post(self, url: str, data: dict[str, str]) -> dict[str, Any]:
        return self._json(await self._http.post(url, data=data))

    @staticmethod
    def _json(response: httpx.Response) -> dict[str, Any]:
        if response.is_success:
            return response.json()
        message = f"Keycloak request failed with status {response.status_code}."
        raise IdentityException(message, status_code=response.status_code)
