"""Names shared by the publishing, consuming and outbox code."""

PRIMARY_EXCHANGE_POSTFIX = ".primary_exchange"
"""Appended to the snake_case message name to form the exchange a message is published to."""

PUBLISH_QUEUE = "platform.publish"
"""Outbox queue holding integration events waiting to be relayed to RabbitMQ."""

INTERNAL_QUEUE = "platform.internal"
"""Outbox queue holding internal commands scheduled to run after the commit."""

NOTIFICATION_QUEUE = "platform.notification"
"""Outbox queue holding domain notifications scheduled to run after the commit."""

WRAPPED_TYPE_HEADER = "wrapped-type"
"""Header naming the domain event inside a stored `DomainNotificationEventWrapper`."""
