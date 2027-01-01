"""Keycloak OAuth 2.0 / OpenID Connect integration, token validation and FastAPI authorization."""

from platform_security.api_key import ApiKey, ApiKeyStore, InMemoryApiKeyStore, Roles
from platform_security.authorization import (
    FORBIDDEN_MESSAGE,
    AuthorizationPolicies,
    ClaimPolicy,
    CurrentPrincipal,
    Policies,
    Policy,
    RolePolicy,
    SecurityContextAccessor,
    SecurityServices,
    add_security,
    authenticate,
    default_api_key_policies,
    require_policy,
    require_principal,
    require_roles,
    require_scopes,
)
from platform_security.keycloak import KeycloakClient, TokenResponse
from platform_security.options import ApiKeyOptions, KeycloakOptions
from platform_security.principal import Principal, principal_from_claims
from platform_security.tokens import (
    JwksKeyResolver,
    SigningKeyResolver,
    StaticKeyResolver,
    TokenValidator,
)

__all__ = [
    "FORBIDDEN_MESSAGE",
    "ApiKey",
    "ApiKeyOptions",
    "ApiKeyStore",
    "AuthorizationPolicies",
    "ClaimPolicy",
    "CurrentPrincipal",
    "InMemoryApiKeyStore",
    "JwksKeyResolver",
    "KeycloakClient",
    "KeycloakOptions",
    "Policies",
    "Policy",
    "Principal",
    "RolePolicy",
    "Roles",
    "SecurityContextAccessor",
    "SecurityServices",
    "SigningKeyResolver",
    "StaticKeyResolver",
    "TokenResponse",
    "TokenValidator",
    "add_security",
    "authenticate",
    "default_api_key_policies",
    "principal_from_claims",
    "require_policy",
    "require_principal",
    "require_roles",
    "require_scopes",
]
