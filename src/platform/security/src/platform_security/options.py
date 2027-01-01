"""Keycloak and API-key settings."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class KeycloakOptions(BaseSettings):
    """``KEYCLOAK_SERVER_URL``, ``KEYCLOAK_REALM`` ... (nested: ``KEYCLOAK_X__Y``)."""

    model_config = SettingsConfigDict(env_prefix="KEYCLOAK_", env_nested_delimiter="__")

    server_url: str = Field(description="Keycloak base URL, e.g. http://localhost:8080.")
    realm: str = Field(description="Realm that issues the tokens.")
    audience: str | None = Field(
        default=None,
        description="Expected `aud`; when None the audience is not verified (use azp/roles).",
    )
    client_id: str | None = Field(
        default=None, description="Client whose `resource_access` roles are also honoured."
    )
    client_secret: SecretStr | None = None
    algorithms: list[str] = Field(default_factory=lambda: ["RS256"])
    leeway_seconds: float = Field(default=0, ge=0, description="Clock skew tolerance.")
    jwks_cache_seconds: float = Field(default=300, gt=0)
    http_timeout_seconds: float = Field(default=10, gt=0)

    @property
    def issuer(self) -> str:
        return f"{self.server_url.rstrip('/')}/realms/{self.realm}"

    @property
    def jwks_url(self) -> str:
        return f"{self.issuer}/protocol/openid-connect/certs"

    @property
    def token_url(self) -> str:
        return f"{self.issuer}/protocol/openid-connect/token"

    @property
    def userinfo_url(self) -> str:
        return f"{self.issuer}/protocol/openid-connect/userinfo"

    @property
    def introspection_url(self) -> str:
        return f"{self.issuer}/protocol/openid-connect/token/introspect"

    @property
    def discovery_url(self) -> str:
        return f"{self.issuer}/.well-known/openid-configuration"


class ApiKeyOptions(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="API_KEY_", env_nested_delimiter="__")

    header_name: str = "X-Api-Key"
    allow_query: bool = Field(
        default=False, description="Also read the key from the query string (leaks into logs)."
    )
