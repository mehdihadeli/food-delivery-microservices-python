"""OpenAPI settings (title, contact, license, security UI mode)."""

from enum import StrEnum

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class SecurityUiMode(StrEnum):
    """Which security scheme the documentation UIs offer."""

    API_KEY = "ApiKey"
    JWT = "Jwt"
    OAUTH2 = "Oauth2"


class OAuthDocsOptions(BaseModel):
    """OAuth2/OIDC settings shown in the documentation UIs (Keycloak realm URLs by default)."""

    authority: str | None = Field(
        default=None, description="Issuer URL, e.g. http://localhost:8080/realms/shop."
    )
    authorization_url: str | None = Field(
        default=None, description="Overrides <authority>/protocol/openid-connect/auth."
    )
    token_url: str | None = Field(
        default=None, description="Overrides <authority>/protocol/openid-connect/token."
    )
    scopes: list[str] = Field(
        default_factory=list, description="Scopes demanded by protected operations."
    )
    openapi_scopes: list[str] = Field(
        default_factory=list, description="Scopes the documentation UIs let the user pick."
    )
    client_id: str | None = Field(
        default=None, description="Public client id pre-filled in Swagger UI."
    )

    def resolved_authorization_url(self) -> str | None:
        if self.authorization_url:
            return self.authorization_url
        return (
            f"{self.authority.rstrip('/')}/protocol/openid-connect/auth" if self.authority else None
        )

    def resolved_token_url(self) -> str | None:
        if self.token_url:
            return self.token_url
        return (
            f"{self.authority.rstrip('/')}/protocol/openid-connect/token"
            if self.authority
            else None
        )


class OpenApiOptions(BaseSettings):
    """``OPENAPI_TITLE=...``; nested values use ``OPENAPI_OAUTH__AUTHORITY=...``."""

    model_config = SettingsConfigDict(env_prefix="OPENAPI_", env_nested_delimiter="__")

    title: str | None = None
    description: str | None = None
    author_name: str | None = None
    author_url: str | None = None
    author_email: str | None = None
    license_name: str = "MIT"
    license_url: str = "https://opensource.org/licenses/MIT"
    security_ui_mode: SecurityUiMode = SecurityUiMode.OAUTH2
    oauth: OAuthDocsOptions = Field(default_factory=OAuthDocsOptions)
    add_correlation_id_header: bool = Field(
        default=True, description="Document the correlation id header on every operation."
    )
