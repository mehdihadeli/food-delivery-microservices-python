import pytest

from food_delivery_contracts.authorization import (
    Permissions,
    Policies,
    Roles,
    Scopes,
    to_permission,
    to_scope,
)

pytestmark = pytest.mark.unit


def should_name_the_roles_when_listed() -> None:
    assert {role.value for role in Roles} == {"admin", "user"}


def should_name_the_policies_when_listed() -> None:
    assert {policy.value for policy in Policies} == {
        "admin",
        "user",
        "catalogs.read",
        "catalogs.write",
    }


def should_define_permissions_for_every_service_when_listed() -> None:
    values = {permission.value for permission in Permissions}

    assert "gateway" in values
    for service in ("catalogs", "orders", "customers", "users"):
        assert {f"{service}.read", f"{service}.write", f"{service}.full"} <= values


def should_replace_the_dot_with_a_colon_when_converting_a_permission_to_a_scope() -> None:
    assert to_scope(Permissions.CATALOGS_WRITE) == "catalogs:write"


def should_replace_the_colon_with_a_dot_when_converting_a_scope_to_a_permission() -> None:
    assert to_permission(Scopes.CATALOGS_READ) == "catalogs.read"


@pytest.mark.parametrize("permission", list(Permissions))
def should_return_the_original_when_a_permission_is_converted_to_a_scope_and_back(
    permission: Permissions,
) -> None:
    assert to_permission(to_scope(permission)) == permission


@pytest.mark.parametrize("permission", list(Permissions))
def should_have_a_matching_scope_when_a_permission_is_defined(permission: Permissions) -> None:
    assert to_scope(permission) in {scope.value for scope in Scopes}


def should_keep_the_standard_scopes_when_listed() -> None:
    assert Scopes.ROLES == "roles"
    assert Scopes.USERS_INFO == "info"
