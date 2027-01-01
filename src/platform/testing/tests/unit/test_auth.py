import pytest

from platform_core.exceptions import UnAuthorizedException
from platform_security import JwksKeyResolver, TokenValidator
from platform_testing import ADMIN_USER, NORMAL_USER, FakeHttpServer, FakeJwtIssuer


@pytest.fixture(scope="module")
def issuer() -> FakeJwtIssuer:
    return FakeJwtIssuer()


async def should_validate_admin_token_when_issued_for_the_admin_user(issuer: FakeJwtIssuer) -> None:
    principal = await issuer.validator().validate(issuer.issue(ADMIN_USER))

    assert principal.subject == ADMIN_USER.user_id
    assert principal.username == ADMIN_USER.user_name
    assert principal.email == ADMIN_USER.email
    assert principal.is_in_role("admin")


async def should_carry_user_role_when_issued_for_the_normal_user(issuer: FakeJwtIssuer) -> None:
    principal = await issuer.validator().validate(issuer.issue(NORMAL_USER))

    assert principal.is_in_role("user")
    assert not principal.is_in_role("admin")


async def should_merge_extra_claims_when_issuing_a_token(issuer: FakeJwtIssuer) -> None:
    token = issuer.issue(ADMIN_USER, claims={"tenant": "acme"})

    principal = await issuer.validator().validate(token)

    assert principal.claims["tenant"] == "acme"


async def should_reject_expired_token_when_lifetime_is_negative(issuer: FakeJwtIssuer) -> None:
    token = issuer.issue(ADMIN_USER, expires_in=-60)

    with pytest.raises(UnAuthorizedException, match="expired"):
        await issuer.validator().validate(token)


async def should_reject_token_when_signed_by_another_issuer(issuer: FakeJwtIssuer) -> None:
    token = FakeJwtIssuer().issue(ADMIN_USER)

    with pytest.raises(UnAuthorizedException, match="invalid"):
        await issuer.validator().validate(token)


async def should_validate_through_jwks_when_key_is_served_over_http(issuer: FakeJwtIssuer) -> None:
    server = FakeHttpServer().start()
    try:
        issuer.serve_jwks(server)
        validator = TokenValidator(issuer.options, JwksKeyResolver(issuer.options))

        principal = await validator.validate(issuer.issue(ADMIN_USER))
    finally:
        server.stop()

    assert principal.subject == ADMIN_USER.user_id
    assert issuer.options.server_url == server.url


def should_describe_server_in_environment_when_pointing_an_app_at_the_issuer() -> None:
    server = FakeHttpServer().start()
    try:
        values = FakeJwtIssuer().environment(server)
    finally:
        server.stop()

    assert values == {
        "KEYCLOAK_SERVER_URL": server.url,
        "KEYCLOAK_REALM": "test",
        "KEYCLOAK_AUDIENCE": "test-api",
        "KEYCLOAK_CLIENT_ID": "test-api",
    }
