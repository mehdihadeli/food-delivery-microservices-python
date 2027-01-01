import catalogs


def should_import_package_when_workspace_is_synced() -> None:
    assert catalogs.__doc__
