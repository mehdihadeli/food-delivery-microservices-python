"""Dependency boundaries.

Platform packages and services must not reach into other services or shared contracts.
"""

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PLATFORM_ROOT = REPOSITORY_ROOT / "src" / "platform"
SERVICES_ROOT = REPOSITORY_ROOT / "src" / "services"
CONTRACTS_MODULE = "food_delivery_contracts"


def _service_directories() -> list[Path]:
    return sorted(path for path in SERVICES_ROOT.iterdir() if path.is_dir())


def _service_modules() -> frozenset[str]:
    # Service directories are kebab-case; their import modules are snake_case.
    return frozenset(path.name.replace("-", "_") for path in _service_directories())


def _platform_source_roots() -> list[Path]:
    return sorted(
        package / "src" for package in PLATFORM_ROOT.iterdir() if (package / "src").is_dir()
    )


def _imported_top_level_modules(source: str) -> set[str]:
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            imported.add(node.module.split(".")[0])
    return imported


def _find_forbidden_imports(source_root: Path, forbidden: frozenset[str]) -> dict[str, set[str]]:
    violations: dict[str, set[str]] = {}
    for path in source_root.rglob("*.py"):
        found = _imported_top_level_modules(path.read_text(encoding="utf-8")) & forbidden
        if found:
            violations[path.relative_to(source_root).as_posix()] = found
    return violations


def should_import_no_service_or_contracts_when_platform_sources_are_scanned() -> None:
    forbidden = _service_modules() | {CONTRACTS_MODULE}
    violations = {
        str(root.parent.relative_to(REPOSITORY_ROOT)): _find_forbidden_imports(root, forbidden)
        for root in _platform_source_roots()
    }

    assert {package: found for package, found in violations.items() if found} == {}


@pytest.mark.parametrize("service_directory", _service_directories(), ids=lambda path: path.name)
def should_import_no_other_service_when_service_sources_are_scanned(
    service_directory: Path,
) -> None:
    own_module = service_directory.name.replace("-", "_")
    forbidden = _service_modules() - {own_module}

    violations = _find_forbidden_imports(service_directory / "src", forbidden)

    assert violations == {}


@pytest.mark.parametrize(
    ("source", "expected_module"),
    [
        ("import catalogs", "catalogs"),
        ("from catalogs.main import app", "catalogs"),
        (f"import {CONTRACTS_MODULE}", CONTRACTS_MODULE),
    ],
)
def should_flag_platform_import_when_service_or_contracts_module_is_simulated(
    tmp_path: Path, source: str, expected_module: str
) -> None:
    (tmp_path / "platform_example").mkdir()
    (tmp_path / "platform_example" / "module.py").write_text(source, encoding="utf-8")
    forbidden = frozenset({"catalogs", CONTRACTS_MODULE})

    violations = _find_forbidden_imports(tmp_path, forbidden)

    assert violations == {"platform_example/module.py": {expected_module}}


def should_flag_other_service_import_when_one_is_simulated(tmp_path: Path) -> None:
    (tmp_path / "catalogs").mkdir()
    (tmp_path / "catalogs" / "module.py").write_text("import orders\n", encoding="utf-8")

    violations = _find_forbidden_imports(tmp_path, frozenset({"orders"}))

    assert violations == {"catalogs/module.py": {"orders"}}


def should_allow_own_service_and_platform_imports_when_scanned(tmp_path: Path) -> None:
    (tmp_path / "catalogs").mkdir()
    (tmp_path / "catalogs" / "module.py").write_text(
        "import json\nfrom platform_core.events import X\nfrom catalogs.main import app\n",
        encoding="utf-8",
    )

    violations = _find_forbidden_imports(tmp_path, frozenset({"orders", CONTRACTS_MODULE}))

    assert violations == {}
