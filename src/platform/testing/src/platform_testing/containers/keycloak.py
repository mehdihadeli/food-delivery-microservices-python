"""Keycloak container that imports the project realm, plus a password-grant login helper."""

import time
from collections.abc import Mapping
from logging import getLogger
from pathlib import Path
from secrets import token_urlsafe
from typing import ClassVar

import httpx
from testcontainers.core.container import DockerContainer

from platform_testing.constants import DEFAULT_TIMEOUT_SECONDS
from platform_testing.containers.base import ContainerFixture
from platform_testing.containers.lifecycle import remove_container, start_container

logger = getLogger(__name__)

KEYCLOAK_PORT = 8080
HTTP_OK = 200
REALM_IMPORT_PATH = "/opt/keycloak/data/import/realm.json"
DEFAULT_REALM = "food-delivery-microservices"
DEFAULT_TEST_CLIENT_ID = "test-resource-owner-password-client"
TEST_USERS: tuple[str, ...] = ("app-admin", "app-user")

REALM_SECRET_NAMES: tuple[str, ...] = (
    "APP_ADMIN_PASSWORD",
    "USER_PASSWORD",
    "TEST_RESOURCE_OWNER_CLIENT_SECRET",
    "TEST_CLIENT_CREDENTIALS_SECRET",
    "APP_CLIENT_CREDENTIALS_SECRET",
    "API_GATEWAY_CLIENT_SECRET",
    "USERS_MICROSERVICE_CLIENT_SECRET",
    "CUSTOMERS_MICROSERVICE_CLIENT_SECRET",
    "CATALOGS_MICROSERVICE_CLIENT_SECRET",
    "ORDERS_MICROSERVICE_CLIENT_SECRET",
)
"""Placeholders in the realm JSON (`${NAME}`) that Keycloak fills from its environment on import."""


def generate_realm_secrets() -> dict[str, str]:
    """Random per-run values for every realm placeholder, so no credential lives in source."""
    return {name: token_urlsafe(24) for name in REALM_SECRET_NAMES}


async def request_access_token(  # noqa: PLR0913 - keyword-only login inputs mirror the OAuth form fields
    *,
    server_url: str,
    realm: str,
    client_id: str,
    client_secret: str,
    username: str,
    password: str,
) -> str:
    """Logs in with the OAuth password grant and returns the access token.

    Raises:
        httpx.HTTPStatusError: When Keycloak rejects the request (for example wrong credentials).
        RuntimeError: When the response carries no access token.
    """
    endpoint = f"{server_url}/realms/{realm}/protocol/openid-connect/token"
    form = {
        "grant_type": "password",
        "client_id": client_id,
        "client_secret": client_secret,
        "username": username,
        "password": password,
    }
    # trust_env=False: a system proxy must not intercept the loopback test server.
    async with httpx.AsyncClient(trust_env=False) as client:
        response = await client.post(endpoint, data=form)
    response.raise_for_status()
    token = response.json().get("access_token")
    if not isinstance(token, str) or not token:
        message = "Keycloak returned no access token."
        raise RuntimeError(message)
    return token


class KeycloakFixture(ContainerFixture):
    """A Keycloak server started with the realm file imported.

    The realm is static for the whole session, so `reset()` does nothing. Use `login_as` to get
    real tokens for the seeded users; the same settings as `environment()` point an application at
    this server.
    """

    name: ClassVar[str] = "keycloak"

    def __init__(
        self,
        image: str,
        *,
        realm_file: Path,
        realm: str = DEFAULT_REALM,
        client_id: str = DEFAULT_TEST_CLIENT_ID,
        secrets_by_name: Mapping[str, str] | None = None,
    ) -> None:
        """Creates the fixture; it does not start the container.

        Args:
            image: Keycloak image, for example `quay.io/keycloak/keycloak:26.4`.
            realm_file: Realm export to import; its `${NAME}` placeholders are filled from
                `secrets_by_name`.
            realm: Realm name the test users belong to.
            client_id: Client used for the password grant (must allow direct access grants).
            secrets_by_name: Values for `REALM_SECRET_NAMES`; generated randomly when omitted.

        Raises:
            ValueError: When a realm placeholder has no value.
        """
        super().__init__(image)
        self._realm_file = realm_file
        self.realm = realm
        self.client_id = client_id
        self._secrets = (
            dict(secrets_by_name) if secrets_by_name is not None else generate_realm_secrets()
        )
        missing = [name for name in REALM_SECRET_NAMES if name not in self._secrets]
        if missing:
            message = f"Missing Keycloak realm placeholder values: {', '.join(missing)}"
            raise ValueError(message)
        self._container: DockerContainer | None = None
        self._server_url: str | None = None

    @property
    def connection_string(self) -> str:
        """Base URL of the Keycloak server, without a trailing slash."""
        if self._server_url is None:
            message = "The keycloak container is not started."
            raise RuntimeError(message)
        return self._server_url

    @property
    def credentials(self) -> dict[str, str]:
        """Passwords of the seeded test users, keyed by username."""
        return {
            "app-admin": self._secrets["APP_ADMIN_PASSWORD"],
            "app-user": self._secrets["USER_PASSWORD"],
        }

    def environment(self) -> dict[str, str]:
        return {
            "KEYCLOAK_SERVER_URL": self.connection_string,
            "KEYCLOAK_REALM": self.realm,
        }

    async def reset(self) -> None:
        """The realm is not changed by tests, so there is nothing to remove."""

    async def login_as(self, username: str) -> str:
        """Returns an access token for a seeded test user.

        Raises:
            ValueError: When `username` is not one of `TEST_USERS`.
            httpx.HTTPStatusError: When Keycloak rejects the login.
        """
        if username not in self.credentials:
            message = f"Unknown test user {username!r}; expected one of {', '.join(TEST_USERS)}."
            raise ValueError(message)
        return await request_access_token(
            server_url=self.connection_string,
            realm=self.realm,
            client_id=self.client_id,
            client_secret=self._secrets["TEST_RESOURCE_OWNER_CLIENT_SECRET"],
            username=username,
            password=self.credentials[username],
        )

    def _start(self) -> None:
        bootstrap_password = token_urlsafe(24)
        container = (
            DockerContainer(self._image)
            .with_exposed_ports(KEYCLOAK_PORT)
            .with_env("KC_BOOTSTRAP_ADMIN_USERNAME", "keycloak-test-admin")
            .with_env("KC_BOOTSTRAP_ADMIN_PASSWORD", bootstrap_password)
            .with_command("start-dev --import-realm")
            .with_volume_mapping(str(self._realm_file), REALM_IMPORT_PATH, "ro")
        )
        for name, value in self._secrets.items():
            container = container.with_env(name, value)
        # Register before starting so a failed start is still stopped by `ContainerFixture.start`.
        self._container = container
        start_container(container)
        host = container.get_container_host_ip()
        port = container.get_exposed_port(KEYCLOAK_PORT)
        self._server_url = f"http://{host}:{port}"
        self._wait_until_realm_is_served()

    def _stop(self) -> None:
        if self._container is not None:
            remove_container(self._container)
            self._container = None

    def _wait_until_realm_is_served(self) -> None:
        """Keycloak imports the realm on first boot; wait until its discovery document answers."""
        url = f"{self.connection_string}/realms/{self.realm}/.well-known/openid-configuration"
        deadline = time.monotonic() + DEFAULT_TIMEOUT_SECONDS
        while True:
            try:
                if httpx.get(url, timeout=5, trust_env=False).status_code == HTTP_OK:
                    return
            except httpx.HTTPError:
                logger.debug("Keycloak is not answering yet at %s", url)
            if time.monotonic() >= deadline:
                message = f"Keycloak did not serve realm {self.realm!r} within the timeout."
                raise RuntimeError(message)
            time.sleep(1)
