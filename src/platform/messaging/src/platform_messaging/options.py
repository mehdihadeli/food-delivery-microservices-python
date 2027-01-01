"""RabbitMQ connection and messaging behavior settings."""

from urllib.parse import quote

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class RabbitMqOptions(BaseSettings):
    """``RABBITMQ_CONNECTION_STRING``, ``RABBITMQ_HOST`` ... (nested: ``RABBITMQ_X__Y``)."""

    model_config = SettingsConfigDict(env_prefix="RABBITMQ_", env_nested_delimiter="__")

    connection_string: SecretStr | None = Field(
        default=None,
        description="Full `amqp://` or `amqps://` URL; overrides host, port and credentials.",
    )
    host: str | None = Field(default=None, description="RabbitMQ host name.")
    port: int = Field(default=5672, ge=1, le=65535, description="AMQP port.")
    username: str = Field(default="guest", description="Login user name.")
    password: SecretStr | None = Field(default=None, description="Login password.")
    virtual_host: str = Field(default="/", description="Virtual host the broker connects to.")
    auto_config_messages_topology: bool = Field(
        default=True,
        description="Declare the registered exchanges, queues and bindings on startup.",
    )
    configure_consume_topology: bool = Field(
        default=False,
        description="When false every message is published with a routing key: the queue "
        "header, else the snake_case message name. When true and no queue is named, the "
        "message is published to the exchange without a routing key.",
    )
    enable_tracing: bool = Field(
        default=True, description="Instrument publishing and consuming with OpenTelemetry spans."
    )
    startup_timeout_seconds: float = Field(
        default=60, gt=0, description="Time allowed to connect and provision the topology."
    )

    def amqp_url(self) -> str:
        """Returns the URL passed to the broker.

        Raises:
            ValueError: If neither `connection_string` nor `host` is configured.
        """
        if self.connection_string is not None:
            return self.connection_string.get_secret_value()
        if not self.host:
            message = "Set RABBITMQ_CONNECTION_STRING or RABBITMQ_HOST."
            raise ValueError(message)
        credentials = quote(self.username, safe="")
        if self.password is not None:
            credentials += ":" + quote(self.password.get_secret_value(), safe="")
        vhost = quote(self.virtual_host, safe="")
        return f"amqp://{credentials}@{self.host}:{self.port}/{vhost}"


class MessagingOptions(BaseSettings):
    """``MESSAGING_OUTBOX_ENABLED``, ``MESSAGING_INBOX_ENABLED`` ... (nested ``MESSAGING_X__Y``)."""

    model_config = SettingsConfigDict(env_prefix="MESSAGING_", env_nested_delimiter="__")

    outbox_enabled: bool = Field(
        default=True,
        description="Store integration events, internal commands and notifications in the "
        "transactional outbox instead of delivering them immediately.",
    )
    inbox_enabled: bool = Field(
        default=True, description="Skip messages whose id was already received."
    )
    outbox_table_name: str = Field(default="outbox", min_length=1)
    outbox_dlq_table_name: str | None = Field(
        default="outbox_dlq",
        description="Table archiving messages that exhaust their deliveries; None disables it.",
    )
    inbox_table_name: str = Field(default="inbox", min_length=1)
    outbox_max_workers: int = Field(
        default=1, ge=1, description="Concurrent workers per outbox queue."
    )
    outbox_fetch_batch_size: int = Field(default=10, ge=1)
    outbox_min_fetch_interval_seconds: float = Field(default=1.0, gt=0)
    outbox_max_fetch_interval_seconds: float = Field(default=10.0, gt=0)
    outbox_max_deliveries: int | None = Field(
        default=None,
        ge=1,
        description="Deliveries before a row is dead-lettered; None retries without limit.",
    )
