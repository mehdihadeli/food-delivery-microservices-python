"""Guards the mediatr feature-slice layout for product features."""

import ast
from pathlib import Path

from catalogs import products

FEATURES_ROOT = Path(products.__file__).parent / "features"
NON_USE_CASE_SUFFIXES = ("_endpoint.py",)
SPLIT_MODULE_SUFFIXES = ("_request.py", "_response.py", "_validator.py", "_dtos.py")


def _version_folders() -> list[Path]:
    return sorted(path for path in FEATURES_ROOT.glob("*/v*") if path.is_dir())


def _feature_modules(version_folder: Path) -> list[Path]:
    return sorted(path for path in version_folder.glob("*.py") if path.name != "__init__.py")


def should_keep_at_most_one_use_case_per_version_folder_when_scanning_features() -> None:
    violations: list[str] = []
    for version_folder in _version_folders():
        use_cases: list[Path] = []
        for module in _feature_modules(version_folder):
            if module.name.endswith(NON_USE_CASE_SUFFIXES):
                continue
            if module.name.endswith(SPLIT_MODULE_SUFFIXES):
                violations.append(f"split module directly under version folder: {module}")
            use_cases.append(module)
        # Event-only feature folders (for example changing_max_threshold) legitimately hold zero.
        if len(use_cases) > 1:
            violations.append(
                f"expected at most one use-case module in {version_folder}, found {len(use_cases)}"
            )

    assert _version_folders(), "no version folders discovered; check FEATURES_ROOT"
    assert violations == []


def should_place_every_domain_event_under_events_domain_when_scanning_features() -> None:
    violations: list[str] = []
    for module in FEATURES_ROOT.rglob("*.py"):
        tree = ast.parse(module.read_text(encoding="utf-8"), filename=str(module))
        defines_domain_event = any(
            isinstance(node, ast.ClassDef)
            and any(
                isinstance(base, ast.Name) and base.id == "DomainEventBase" for base in node.bases
            )
            for node in tree.body
        )
        if defines_domain_event and not (
            module.parent.name == "domain" and module.parent.parent.name == "events"
        ):
            violations.append(f"domain event outside events/domain: {module}")

    assert violations == []


def should_not_use_postponed_annotations_when_scanning_features() -> None:
    violations: list[str] = []
    for module in FEATURES_ROOT.rglob("*.py"):
        tree = ast.parse(module.read_text(encoding="utf-8"), filename=str(module))
        violations.extend(
            f"postponed annotations in {module}"
            for node in tree.body
            if isinstance(node, ast.ImportFrom)
            and node.module == "__future__"
            and any(alias.name == "annotations" for alias in node.names)
        )

    assert violations == []
