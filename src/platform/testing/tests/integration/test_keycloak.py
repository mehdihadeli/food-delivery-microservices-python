import jwt
import pytest

from platform_testing.containers import KeycloakFixture


@pytest.mark.keycloak
@pytest.mark.parametrize("username", ["app-admin", "app-user"])
async def should_issue_token_naming_user_when_logging_in_with_realm_credentials(
    keycloak_container: KeycloakFixture, username: str
) -> None:
    token = await keycloak_container.login_as(username)

    claims = jwt.decode(token, options={"verify_signature": False})
    assert claims["preferred_username"] == username
