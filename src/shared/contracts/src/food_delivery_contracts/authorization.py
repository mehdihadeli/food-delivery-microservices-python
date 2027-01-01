"""Role, policy, permission and scope names shared by the services and the identity provider.

A permission such as `catalogs.write` appears as the scope `catalogs:write` in tokens.
"""

from enum import StrEnum


class Roles(StrEnum):
    ADMIN = "admin"
    USER = "user"


class Policies(StrEnum):
    ADMIN = "admin"
    USER = "user"
    CATALOGS_READ = "catalogs.read"
    CATALOGS_WRITE = "catalogs.write"


class Permissions(StrEnum):
    GATEWAY = "gateway"
    CATALOGS_READ = "catalogs.read"
    CATALOGS_WRITE = "catalogs.write"
    CATALOGS_FULL = "catalogs.full"
    ORDERS_READ = "orders.read"
    ORDERS_WRITE = "orders.write"
    ORDERS_FULL = "orders.full"
    CUSTOMERS_READ = "customers.read"
    CUSTOMERS_WRITE = "customers.write"
    CUSTOMERS_FULL = "customers.full"
    USERS_READ = "users.read"
    USERS_WRITE = "users.write"
    USERS_FULL = "users.full"


class Scopes(StrEnum):
    ROLES = "roles"
    USERS_INFO = "info"
    GATEWAY = "gateway"
    CATALOGS_READ = "catalogs:read"
    CATALOGS_WRITE = "catalogs:write"
    CATALOGS_FULL = "catalogs:full"
    ORDERS_READ = "orders:read"
    ORDERS_WRITE = "orders:write"
    ORDERS_FULL = "orders:full"
    CUSTOMERS_READ = "customers:read"
    CUSTOMERS_WRITE = "customers:write"
    CUSTOMERS_FULL = "customers:full"
    USERS_READ = "users:read"
    USERS_WRITE = "users:write"
    USERS_FULL = "users:full"


def to_scope(permission: str) -> str:
    """Returns the scope for a permission (`catalogs.write` -> `catalogs:write`)."""
    return permission.replace(".", ":")


def to_permission(scope: str) -> str:
    """Returns the permission for a scope (`catalogs:write` -> `catalogs.write`)."""
    return scope.replace(":", ".")
