"""Checks for the EventStore sample's offline and live commands."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SAMPLE = Path(__file__).resolve().parents[1] / "main.py"


def should_store_events_in_memory_when_running_demo() -> None:
    environment = os.environ | {"EVENT_STORE_CONNECTION_STRING": "esdb://invalid:1?tls=false"}
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "demo"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "stale append rejected" in result.stdout


def should_fail_when_live_configuration_is_missing() -> None:
    environment = os.environ.copy()
    environment.pop("EVENT_STORE_CONNECTION_STRING", None)
    environment.pop("EVENT_STORE_HOST", None)
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "live"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "Set EVENT_STORE_CONNECTION_STRING or EVENT_STORE_HOST" in result.stderr


@pytest.mark.integration
@pytest.mark.skipif(
    not (os.environ.get("EVENT_STORE_CONNECTION_STRING") or os.environ.get("EVENT_STORE_HOST")),
    reason="EventStore connection not configured",
)
def should_read_order_events_when_eventstore_is_available() -> None:
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "live"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert "eventstore: verified order events" in result.stdout
