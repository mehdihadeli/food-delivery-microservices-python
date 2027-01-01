import re

import pytest

from food_delivery_contracts.resources import Api, MongoDatabase, PostgresDatabase, RedisCache, Ui

pytestmark = pytest.mark.unit

_KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def should_name_the_catalogs_resources_when_read() -> None:
    assert PostgresDatabase.CATALOGS == "pg-catalogsdb"
    assert MongoDatabase.CATALOGS == "mongo-catalogsdb"
    assert RedisCache.CATALOGS == "redis-catalogs"
    assert Api.CATALOGS == "catalogs"


@pytest.mark.parametrize("group", [PostgresDatabase, MongoDatabase, RedisCache, Api, Ui])
def should_use_kebab_case_when_a_resource_name_is_read(group: type) -> None:
    names = [value for key, value in vars(group).items() if key.isupper()]

    assert names
    assert all(_KEBAB.match(name) for name in names)
