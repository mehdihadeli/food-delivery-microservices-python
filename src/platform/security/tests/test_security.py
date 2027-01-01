from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends, FastAPI

from platform_core.exceptions import IdentityException, UnAuthorizedException
from platform_security import (
    ApiKey,
    ApiKeyOptions,
    AuthorizationPolicies,
    ClaimPolicy,
    CurrentPrincipal,
    InMemoryApiKeyStore,
    KeycloakClient,
    KeycloakOptions,
    Policies,
    Principal,
    RolePolicy,
    Roles,
    SecurityContextAccessor,
    StaticKeyResolver,
    TokenValidator,
    add_security,
    default_api_key_policies,
    principal_from_claims,
    require_policy,
    require_roles,
    require_scopes,
)
from platform_web import add_problem_details


def make_validator(options: KeycloakOptions, public_pem: bytes) -> TokenValidator:
    return TokenValidator(options, StaticKeyResolver(public_pem))


async def should_return_principal_when_token_is_valid(
    options: KeycloakOptions, public_pem: bytes, make_token: Callable[..., str]
) -> None:
    token = make_token()

    principal = await make_validator(options, public_pem).validate(token)

    assert principal.subject == "user-1"
    assert principal.username == "alice"
    assert principal.roles == {"customer", "admin"}
    assert principal.scopes == {"openid", "shop.read"}
    assert principal.token == token


async def should_raise_expired_message_when_token_is_expired(
    options: KeycloakOptions, public_pem: bytes, make_token: Callable[..., str]
) -> None:
    validator = make_validator(options, public_pem)

    with pytest.raises(UnAuthorizedException) as raised:
        await validator.validate(make_token(expires_in=-10))

    assert raised.value.message == "The Token is expired."


@pytest.mark.parametrize(
    "overrides",
    [{"iss": "http://evil.test/realms/shop"}, {"aud": "other"}],
)
async def should_reject_token_when_issuer_or_audience_mismatch(
    options: KeycloakOptions,
    public_pem: bytes,
    make_token: Callable[..., str],
    overrides: dict[str, Any],
) -> None:
    validator = make_validator(options, public_pem)

    with pytest.raises(UnAuthorizedException):
        await validator.validate(make_token(**overrides))


async def should_reject_token_when_signed_with_another_key(
    options: KeycloakOptions,
    public_pem: bytes,
    make_token: Callable[..., str],
    other_rsa_key: rsa.RSAPrivateKey,
) -> None:
    validator = make_validator(options, public_pem)

    with pytest.raises(UnAuthorizedException):
        await validator.validate(make_token(key=other_rsa_key))


async def should_reject_unsigned_token_when_algorithm_none(
    options: KeycloakOptions, public_pem: bytes
) -> None:
    unsigned = jwt.encode({"sub": "x", "iss": options.issuer}, key="", algorithm="none")
    validator = make_validator(options, public_pem)

    with pytest.raises(UnAuthorizedException):
        await validator.validate(unsigned)


async def should_reject_token_when_exp_claim_is_missing(
    options: KeycloakOptions, public_pem: bytes, rsa_key: rsa.RSAPrivateKey
) -> None:
    token = jwt.encode({"sub": "x", "iss": options.issuer, "aud": "shop-api"}, rsa_key, "RS256")

    with pytest.raises(UnAuthorizedException):
        await make_validator(options, public_pem).validate(token)


async def should_skip_audience_when_audience_is_not_configured(
    public_pem: bytes, make_token: Callable[..., str]
) -> None:
    options = KeycloakOptions(server_url="http://keycloak.test", realm="shop")

    principal = await make_validator(options, public_pem).validate(make_token(aud="anything"))

    assert principal.subject == "user-1"


async def should_reject_blank_token_when_validating(
    options: KeycloakOptions, public_pem: bytes
) -> None:
    with pytest.raises(UnAuthorizedException):
        await make_validator(options, public_pem).validate("  ")


def should_derive_urls_when_options_are_built() -> None:
    options = KeycloakOptions(server_url="http://kc:8080/", realm="shop")

    assert options.issuer == "http://kc:8080/realms/shop"
    assert options.jwks_url.endswith("/protocol/openid-connect/certs")
    assert options.token_url.endswith("/protocol/openid-connect/token")


def should_read_options_from_environment_when_prefixed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KEYCLOAK_SERVER_URL", "http://kc")
    monkeypatch.setenv("KEYCLOAK_REALM", "r")
    monkeypatch.setenv("KEYCLOAK_CLIENT_SECRET", "s3cret")

    options = KeycloakOptions()

    assert options.realm == "r"
    assert "s3cret" not in repr(options)


def should_collect_realm_and_client_roles_when_mapping_claims() -> None:
    claims = {
        "sub": "1",
        "scope": "a b",
        "realm_access": {"roles": ["r1"]},
        "resource_access": {"c": {"roles": ["r2"]}, "other": {"roles": ["r3"]}},
    }

    principal = principal_from_claims(claims, client_id="c")

    assert principal.roles == {"r1", "r2"}
    assert principal.role == "r1"
    assert principal.has_scope("a")
    assert principal.has_claim("sub", "1")
    assert not principal.has_claim("sub", "2")
    assert not principal.has_claim("missing")


def should_match_list_claim_values_when_checking_claim() -> None:
    principal = Principal(subject="1", claims={"groups": ["a", "b"]})

    assert principal.has_claim("groups", "b")
    assert not principal.has_claim("groups", "c")


async def should_find_key_by_value_when_using_in_memory_store() -> None:
    store = InMemoryApiKeyStore(
        [ApiKey(1, "Admin1", "key-1", datetime(2021, 1, 1, tzinfo=UTC), frozenset({Roles.ADMIN}))]
    )

    found = await store.get("key-1")

    assert found is not None
    assert found.to_principal().is_in_role(Roles.ADMIN)
    assert await store.get("nope") is None


async def should_request_client_credentials_when_calling_keycloak(
    options: KeycloakOptions,
) -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = request.content.decode()
        return httpx.Response(200, json={"access_token": "abc", "expires_in": 60})

    options = options.model_copy(update={"client_secret": None})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        token = await KeycloakClient(options, http).client_credentials(["shop.read"])

    assert token.expires_in == 60
    assert seen["url"] == options.token_url
    assert "grant_type=client_credentials" in seen["body"]
    assert "scope=shop.read" in seen["body"]


async def should_raise_identity_exception_when_keycloak_fails(options: KeycloakOptions) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(401, json={}))
    async with httpx.AsyncClient(transport=transport) as http:
        client = KeycloakClient(options, http)
        with pytest.raises(IdentityException) as raised:
            await client.refresh("r")

    assert raised.value.status_code == 401


def create_app(options: KeycloakOptions, public_pem: bytes) -> FastAPI:
    app = FastAPI()
    add_problem_details(app)
    add_security(
        app,
        validator=make_validator(options, public_pem),
        api_keys=InMemoryApiKeyStore(
            [
                ApiKey(
                    1, "Admin1", "key-1", datetime(2021, 1, 1, tzinfo=UTC), frozenset({Roles.ADMIN})
                )
            ]
        ),
        api_key_options=ApiKeyOptions(),
        policies=[
            *default_api_key_policies(),
            RolePolicy("Staff", ("admin",)),
            ClaimPolicy("Verified", {"email": "alice@example.test"}),
        ],
    )

    @app.get("/me")
    async def me(principal: CurrentPrincipal) -> dict[str, Any]:
        accessor = SecurityContextAccessor()
        return {
            "sub": principal.subject,
            "accessor": accessor.user_id,
            "authenticated": accessor.is_authenticated,
        }

    @app.get("/admin", dependencies=[Depends(require_roles("admin"))])
    async def admin() -> str:
        return "ok"

    @app.get("/scoped", dependencies=[Depends(require_scopes("shop.write"))])
    async def scoped() -> str:
        return "ok"

    @app.get("/staff", dependencies=[Depends(require_policy("Staff"))])
    async def staff() -> str:
        return "ok"

    @app.get("/verified", dependencies=[Depends(require_policy("Verified"))])
    async def verified() -> str:
        return "ok"

    @app.get("/only-admins", dependencies=[Depends(require_policy(Policies.ONLY_ADMINS))])
    async def only_admins() -> str:
        return "ok"

    return app


async def call(app: FastAPI, path: str, **headers: str) -> httpx.Response:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path, headers={k.replace("_", "-"): v for k, v in headers.items()})


async def should_return_401_problem_when_no_credentials(
    options: KeycloakOptions, public_pem: bytes
) -> None:
    response = await call(create_app(options, public_pem), "/me")

    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/problem+json")


async def should_authenticate_when_bearer_token_is_valid(
    options: KeycloakOptions, public_pem: bytes, make_token: Callable[..., str]
) -> None:
    response = await call(
        create_app(options, public_pem), "/me", Authorization=f"Bearer {make_token()}"
    )

    assert response.json() == {"sub": "user-1", "accessor": "user-1", "authenticated": True}


async def should_return_401_when_bearer_token_is_expired(
    options: KeycloakOptions, public_pem: bytes, make_token: Callable[..., str]
) -> None:
    response = await call(
        create_app(options, public_pem), "/me", Authorization=f"Bearer {make_token(expires_in=-5)}"
    )

    assert response.status_code == 401
    assert "expired" in response.text


async def should_authenticate_when_api_key_is_valid(
    options: KeycloakOptions, public_pem: bytes
) -> None:
    app = create_app(options, public_pem)

    ok = await call(app, "/me", X_Api_Key="key-1")
    bad = await call(app, "/me", X_Api_Key="wrong")

    assert ok.json()["sub"] == "Admin1"
    assert bad.status_code == 401


async def should_return_403_when_role_is_missing(
    options: KeycloakOptions, public_pem: bytes, make_token: Callable[..., str]
) -> None:
    app = create_app(options, public_pem)
    token = make_token(resource_access={})

    forbidden = await call(app, "/admin", Authorization=f"Bearer {token}")
    allowed = await call(app, "/admin", Authorization=f"Bearer {make_token()}")

    assert forbidden.status_code == 403
    assert allowed.status_code == 200


async def should_return_403_when_scope_is_missing(
    options: KeycloakOptions, public_pem: bytes, make_token: Callable[..., str]
) -> None:
    response = await call(
        create_app(options, public_pem), "/scoped", Authorization=f"Bearer {make_token()}"
    )

    assert response.status_code == 403


async def should_evaluate_registered_policies_when_required(
    options: KeycloakOptions, public_pem: bytes, make_token: Callable[..., str]
) -> None:
    app = create_app(options, public_pem)
    auth = {"Authorization": f"Bearer {make_token()}"}

    assert (await call(app, "/staff", **auth)).status_code == 200
    assert (await call(app, "/verified", **auth)).status_code == 200
    assert (await call(app, "/only-admins", **auth)).status_code == 403
    assert (await call(app, "/only-admins", X_Api_Key="key-1")).status_code == 200


async def should_fail_clearly_when_security_is_not_configured() -> None:
    app = FastAPI()

    @app.get("/me")
    async def me(principal: CurrentPrincipal) -> str:
        return principal.subject

    response = await call(app, "/me")

    assert response.status_code == 500


def should_raise_lookup_error_when_policy_is_unknown() -> None:
    with pytest.raises(LookupError):
        AuthorizationPolicies().get("x")
