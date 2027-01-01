"""Keycloak bearer-token authentication for Catalogs routes.

Routes opt in to authorization with dependencies from ``authorization.py``. The health
endpoints stay anonymous.
"""

from fastapi import FastAPI

from catalogs.shared.extensions.host_application_builder.authorization import keycloak_options
from platform_security import TokenValidator, add_security


def add_custom_authentication(app: FastAPI) -> None:
    add_security(app, validator=TokenValidator(keycloak_options()))
