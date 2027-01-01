"""Checks for the messaging sample's offline and live commands."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SAMPLE = Path(__file__).resolve().parents[1] / "main.py"


def should_use_null_bus_without_exposing_credentials_when_running_demo() -> None:
    environment = os.environ | {"RABBITMQ_CONNECTION_STRING": "amqp://user:secret@invalid:1/"}
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "demo"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "published to null bus" in result.stdout
    assert "secret" not in result.stdout


def should_fail_when_live_configuration_is_missing() -> None:
    environment = os.environ.copy()
    environment.pop("RABBITMQ_CONNECTION_STRING", None)
    environment.pop("RABBITMQ_HOST", None)
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "live"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "Set RABBITMQ_CONNECTION_STRING or RABBITMQ_HOST" in result.stderr


@pytest.mark.integration
@pytest.mark.skipif(
    not (os.environ.get("RABBITMQ_CONNECTION_STRING") or os.environ.get("RABBITMQ_HOST")),
    reason="RabbitMQ connection not configured",
)
def should_deliver_order_event_when_rabbitmq_is_available() -> None:
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SAMPLE), "live"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert "rabbitmq: published and received order event" in result.stdout
