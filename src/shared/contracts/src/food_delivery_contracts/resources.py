"""Kebab-case names of the databases, caches and APIs the services refer to."""

from typing import Final


class PostgresDatabase:
    CATALOGS: Final = "pg-catalogsdb"
    CUSTOMERS: Final = "pg-customersdb"
    IDENTITY: Final = "pg-identitydb"
    ORDERS: Final = "pg-ordersdb"
    HEALTH: Final = "healthdb"


class MongoDatabase:
    CATALOGS: Final = "mongo-catalogsdb"
    CUSTOMERS: Final = "mongo-customersdb"
    IDENTITY: Final = "mongo-identitydb"
    ORDERS: Final = "mongo-ordersdb"


class RedisCache:
    CATALOGS: Final = "redis-catalogs"
    CUSTOMERS: Final = "redis-customers"
    IDENTITY: Final = "redis-identity"
    ORDERS: Final = "redis-orders"


class Api:
    CATALOGS: Final = "catalogs"
    CUSTOMERS: Final = "customers"
    IDENTITY: Final = "identity"
    ORDERS: Final = "orders"
    GATEWAY: Final = "gateway"
    API_BFF: Final = "api-bff"
    SPA_BFF: Final = "spa-bff"


class Ui:
    BLAZOR: Final = "blazor-ui"
    REACT: Final = "react-ui"
