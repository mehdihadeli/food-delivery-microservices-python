"""Keycloak authorization for Catalogs routes.

The audience and client id are fixed to the Catalogs client, so they are not read from the
environment. Only the server URL and realm are configured through ``KEYCLOAK_*``.
"""

from fastapi import Depends

from platform_security import KeycloakOptions, require_roles

CATALOGS_CLIENT_ID = "catalogs-microservice-client"

READ_ROLES = ("catalogs:read", "catalogs:read-write", "admin")
WRITE_ROLES = ("catalogs:write", "catalogs:read-write", "admin")

CATALOGS_READ = Depends(require_roles(*READ_ROLES))
CATALOGS_WRITE = Depends(require_roles(*WRITE_ROLES))


def keycloak_options() -> KeycloakOptions:
    """Build Keycloak options; ``server_url`` and ``realm`` come from the environment."""
    return KeycloakOptions(audience=CATALOGS_CLIENT_ID, client_id=CATALOGS_CLIENT_ID)
