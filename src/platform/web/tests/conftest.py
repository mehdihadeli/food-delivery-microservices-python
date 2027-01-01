from collections.abc import Callable
from pathlib import Path

import pytest


@pytest.fixture
def write_package() -> Callable[[Path, str, dict[str, str]], None]:
    """Writes a throwaway importable package into ``root``."""

    def write(root: Path, name: str, files: dict[str, str]) -> None:
        package = root / name
        package.mkdir(parents=True)
        (package / "__init__.py").write_text("", encoding="utf-8")
        for relative, content in files.items():
            target = package / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

    return write
