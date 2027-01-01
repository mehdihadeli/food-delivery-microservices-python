"""Checks for the PostgreSQL sample's offline and live commands."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SAMPLE = Path(__file__).resolve().parents[1] / "main.py"


def should_translate_sql_without_connecting_when_running_demo() -> None:
    environment = os.environ | {"POSTGRES_CONNECTION_STRING": "postgresql://invalid:1/nope"}
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "demo"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "where clause:" in result.stdout


def should_fail_when_live_configuration_is_missing() -> None:
    environment = os.environ.copy()
    environment.pop("POSTGRES_CONNECTION_STRING", None)
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "live"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "POSTGRES_CONNECTION_STRING is not configured" in result.stderr


@pytest.mark.integration
@pytest.mark.skipif(
    not os.environ.get("POSTGRES_CONNECTION_STRING"), reason="PostgreSQL URL not configured"
)
def should_query_matching_restaurants_when_postgres_is_available() -> None:
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "live"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert "Pizza House" in result.stdout
