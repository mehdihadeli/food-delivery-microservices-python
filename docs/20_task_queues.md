# Messaging

`platform-messaging` (`platform_messaging`) supplies two factories built on FastStream:

- `create_rabbit_broker`: a FastStream `RabbitBroker` built from
  `RabbitMqOptions`, a `pydantic-settings` class. Its password is a secret
  type and is not shown in `repr`.
- `create_outbox_broker`: a faststream-outbox `OutboxBroker` bound to a
  PostgreSQL engine. Publishing writes an outbox row in the caller's
  transaction, and a relay delivers it to RabbitMQ after commit.

The outbox requires PostgreSQL 13 or newer. The factory rejects other engines
with `ValueError`. The package declares the outbox table with
`make_outbox_table` but does not create it; the owning application provides the
Alembic migration.

```python
from platform_messaging import RabbitMqOptions, create_rabbit_broker

broker = create_rabbit_broker(RabbitMqOptions())
```

`RabbitMqOptions` is a `pydantic-settings` class, so its values come from
environment variables of the owning application. Store passwords in `SecretStr`
settings and never commit credentials. Outbox delivery
is at-least-once, so handlers must be idempotent.

Test handlers with `TestRabbitBroker`, which needs no running RabbitMQ server.
Integration tests use real RabbitMQ and PostgreSQL containers via testcontainers,
which require Docker. Run the package tests with:

```bash
uv run python -m pytest src/platform/messaging/tests --no-cov
```

Reference: [FastStream RabbitMQ](https://faststream.ag2.ai/latest/rabbit/) and
[faststream-outbox](https://github.com/modern-python/faststream-outbox).
