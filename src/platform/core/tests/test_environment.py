"""Tests for explicit environment file loading."""

import os
from pathlib import Path

import pytest

from platform_core.environment import load_environment


def should_load_values_when_environment_file_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PLATFORM_SAMPLE_VALUE", raising=False)
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    path = tmp_path / ".env"
    path.write_text("PLATFORM_SAMPLE_VALUE=from_file\n", encoding="utf-8")

    assert load_environment(path)
    assert os.environ["PLATFORM_SAMPLE_VALUE"] == "from_file"
    monkeypatch.delenv("PLATFORM_SAMPLE_VALUE")


def should_keep_existing_values_when_loading_environment_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PLATFORM_SAMPLE_VALUE", "from_system")
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    path = tmp_path / ".env"
    path.write_text("PLATFORM_SAMPLE_VALUE=from_file\n", encoding="utf-8")

    load_environment(path)

    assert os.environ["PLATFORM_SAMPLE_VALUE"] == "from_system"
    load_environment(path, override=True)
    assert os.environ["PLATFORM_SAMPLE_VALUE"] == "from_file"


def should_return_false_when_environment_file_is_missing(tmp_path: Path) -> None:
    assert not load_environment(tmp_path / "missing.env")
