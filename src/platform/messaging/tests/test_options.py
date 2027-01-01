import pytest
from pydantic import SecretStr, ValidationError

from platform_messaging.options import MessagingOptions, RabbitMqOptions


def should_build_the_url_from_parts_when_no_connection_string_is_set() -> None:
    options = RabbitMqOptions(
        host="mq",
        port=5673,
        username="u s",
        password=SecretStr("p@ss"),
        virtual_host="/v",
    )

    assert options.amqp_url() == "amqp://u%20s:p%40ss@mq:5673/%2Fv"


def should_prefer_the_connection_string_when_both_are_set() -> None:
    options = RabbitMqOptions(connection_string=SecretStr("amqp://a:b@c/"), host="ignored")

    assert options.amqp_url() == "amqp://a:b@c/"


def should_fail_when_nothing_is_configured() -> None:
    with pytest.raises(ValueError, match="RABBITMQ_HOST"):
        RabbitMqOptions().amqp_url()


def should_read_settings_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RABBITMQ_HOST", "envhost")
    monkeypatch.setenv("MESSAGING_OUTBOX_ENABLED", "false")

    assert RabbitMqOptions().host == "envhost"
    assert MessagingOptions().outbox_enabled is False


def should_reject_invalid_values_when_validating_messaging_options() -> None:
    with pytest.raises(ValidationError):
        MessagingOptions(outbox_max_workers=0)
