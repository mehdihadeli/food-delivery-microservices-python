"""Checks for the MongoDB sample's offline and live commands."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SAMPLE = Path(__file__).resolve().parents[1] / "main.py"


def should_build_filter_without_connecting_when_running_demo() -> None:
    environment = os.environ | {"MONGO_CONNECTION_STRING": "mongodb://invalid:1/eshop"}
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "demo"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "filter:" in result.stdout


def should_fail_when_live_configuration_is_missing() -> None:
    environment = os.environ.copy()
    environment.pop("MONGO_CONNECTION_STRING", None)
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "live"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "MONGO_CONNECTION_STRING is not configured" in result.stderr


@pytest.mark.integration
@pytest.mark.skipif(
    not os.environ.get("MONGO_CONNECTION_STRING"), reason="MongoDB URL not configured"
)
def should_query_matching_restaurant_when_mongodb_is_available() -> None:
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "live"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert "mongo: matching restaurant: Pizza House" in result.stdout
