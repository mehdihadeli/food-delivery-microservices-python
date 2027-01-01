"""Build MongoDB queries offline or run them against a live database."""

import asyncio
from dataclasses import dataclass
from logging import getLogger
from uuid import uuid4

from platform_abstractions.specification import Field, Sort
from platform_persistence_mongo.client import create_client, get_database
from platform_persistence_mongo.codec import EntityCodec
from platform_persistence_mongo.options import MongoOptions
from platform_persistence_mongo.query import build_filter, build_sort

logger = getLogger(__name__)


@dataclass
class Restaurant:
    id: str
    name: str
    cuisine: str
    rating: int


async def _run_live() -> None:
    options = MongoOptions()
    client = create_client(options)
    codec = EntityCodec(Restaurant)
    restaurant = Restaurant(id=uuid4().hex, name="Pizza House", cuisine="Italian", rating=5)
    try:
        collection = get_database(client, options)["platform_sample_restaurants"]
        await collection.insert_one(codec.to_document(restaurant))
        try:
            criteria = Field("id").eq(restaurant.id) & Field("rating").ge(4)
            document = await collection.find_one(build_filter(codec, criteria))
            if document is None or codec.from_document(document) != restaurant:
                message = "MongoDB did not return the stored restaurant"
                raise RuntimeError(message)
            print(f"mongo: matching restaurant: {restaurant.name}")  # noqa: T201
        finally:
            await collection.delete_one({"_id": restaurant.id})
    finally:
        await client.close()


def run_live() -> None:
    asyncio.run(_run_live())


def run_demo() -> None:
    codec = EntityCodec(Restaurant)
    criteria = Field("cuisine").is_in(["Italian"]) & Field("rating").ge(4)
    filter_document = build_filter(codec, criteria)
    sort_document = build_sort(codec, (Sort(field="rating", descending=True),))
    logger.debug("Built filter %s", filter_document)
    print(f"filter: {filter_document}")  # noqa: T201
    print(f"sort: {sort_document}")  # noqa: T201
