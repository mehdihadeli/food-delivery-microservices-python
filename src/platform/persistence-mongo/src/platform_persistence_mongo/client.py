"""Creation of the async client and database handle."""

from typing import Any

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from platform_persistence_mongo.options import MongoOptions

type MongoClient = AsyncMongoClient[dict[str, Any]]
type MongoDatabase = AsyncDatabase[dict[str, Any]]


def create_client(options: MongoOptions) -> AsyncMongoClient[dict[str, Any]]:
    """Builds the client; connections open lazily on the first operation.

    Datetimes are returned timezone-aware (UTC), so entities never receive naive values.

    Raises:
        ValueError: When no connection string is configured.
    """
    if options.connection_string is None:
        message = "MONGO_CONNECTION_STRING is not configured."
        raise ValueError(message)
    return AsyncMongoClient(
        options.connection_string.get_secret_value(),
        uuidRepresentation=options.uuid_representation,
        tz_aware=True,
        maxPoolSize=options.max_pool_size,
        serverSelectionTimeoutMS=options.server_selection_timeout_ms,
    )


def get_database(
    client: AsyncMongoClient[dict[str, Any]], options: MongoOptions
) -> AsyncDatabase[dict[str, Any]]:
    """The configured database, else the one named in the connection string.

    Raises:
        pymongo.errors.ConfigurationError: When neither names a database.
    """
    if options.database_name:
        return client.get_database(options.database_name)
    return client.get_default_database()
