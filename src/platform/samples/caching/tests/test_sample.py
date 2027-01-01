"""Checks for the caching sample's offline and live commands."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SAMPLE = Path(__file__).resolve().parents[1] / "main.py"


def should_cache_locally_when_running_demo() -> None:
    environment = os.environ | {"CACHE_REDIS__CONNECTION_URL": "redis://invalid:1/0"}
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "demo"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "pizza-palace still cached: False" in result.stdout


def should_fail_when_live_configuration_is_missing() -> None:
    environment = os.environ.copy()
    environment.pop("CACHE_REDIS__CONNECTION_URL", None)
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "live"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "CACHE_REDIS__CONNECTION_URL is not configured" in result.stderr


@pytest.mark.integration
@pytest.mark.skipif(
    not os.environ.get("CACHE_REDIS__CONNECTION_URL"), reason="Redis URL not configured"
)
def should_invalidate_menu_when_redis_is_available() -> None:
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "live"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert "menu stored, retrieved, and invalidated" in result.stdout
