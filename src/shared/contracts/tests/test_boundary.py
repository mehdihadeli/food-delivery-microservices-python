import ast
import sys
from pathlib import Path

import pytest

import food_delivery_contracts

pytestmark = pytest.mark.unit

_ALLOWED = frozenset(sys.stdlib_module_names) | {
    "food_delivery_contracts",
    "platform_core",
    "pydantic",
}


def _forbidden_imports(source: str) -> set[str]:
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            imported.add(node.module.split(".")[0])
    return imported - _ALLOWED


def should_import_no_service_module_when_the_package_sources_are_scanned() -> None:
    package_dir = Path(food_delivery_contracts.__file__).parent
    violations = {
        str(path.relative_to(package_dir)): found
        for path in package_dir.rglob("*.py")
        if (found := _forbidden_imports(path.read_text(encoding="utf-8")))
    }

    assert violations == {}


@pytest.mark.parametrize("source", ["import catalogs", "from catalogs.main import app"])
def should_flag_a_service_import_when_one_is_simulated(source: str) -> None:
    assert _forbidden_imports(source) == {"catalogs"}


def should_allow_platform_and_standard_imports_when_scanned() -> None:
    assert _forbidden_imports("import json\nfrom platform_core.events import X\n") == set()
