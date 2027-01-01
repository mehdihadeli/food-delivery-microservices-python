"""MongoDB persistence on the async PyMongo client.

The counterpart of the .NET `BuildingBlocks.Persistence.Mongo` package: a repository over
`Specification`, a unit of work with transactions and domain-event publishing, a mediator
transaction behavior and a Dishka provider.
"""

from platform_persistence_mongo.client import (
    MongoClient,
    MongoDatabase,
    create_client,
    get_database,
)
from platform_persistence_mongo.codec import (
    EntityCodec,
    FieldMap,
    collection_name_for,
    to_bson_value,
)
from platform_persistence_mongo.context import Command, MongoDbContext, TransactionSupport
from platform_persistence_mongo.di import MongoProvider
from platform_persistence_mongo.health import MongoPinger
from platform_persistence_mongo.options import MongoOptions
from platform_persistence_mongo.query import build_filter, build_sort
from platform_persistence_mongo.repository import MongoRepository
from platform_persistence_mongo.transaction_behavior import MongoTransactionBehavior
from platform_persistence_mongo.unit_of_work import MongoUnitOfWork

__all__ = [
    "Command",
    "EntityCodec",
    "FieldMap",
    "MongoClient",
    "MongoDatabase",
    "MongoDbContext",
    "MongoOptions",
    "MongoPinger",
    "MongoProvider",
    "MongoRepository",
    "MongoTransactionBehavior",
    "MongoUnitOfWork",
    "TransactionSupport",
    "build_filter",
    "build_sort",
    "collection_name_for",
    "create_client",
    "get_database",
    "to_bson_value",
]
