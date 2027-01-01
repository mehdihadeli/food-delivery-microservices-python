import aio_pika
import pytest
from fastapi import FastAPI
from pymongo import AsyncMongoClient
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from platform_testing import (
    ApplicationDefinition,
    DockerUnavailableError,
    MongoFixture,
    PostgresFixture,
    RabbitMqFixture,
    RedisFixture,
    SharedFixture,
)

# These tests own their application_definition-free containers, so they never start the
# sample app; the fixtures below are the session-scoped ones registered by the plugin.


async def should_truncate_every_table_but_migration_history_when_postgres_is_reset(
    postgres_container: PostgresFixture,
) -> None:
    engine = create_async_engine(postgres_container.connection_string)
    try:
        async with engine.begin() as connection:
            await connection.execute(text("CREATE TABLE IF NOT EXISTS alembic_version (v TEXT)"))
            await connection.execute(text("CREATE TABLE IF NOT EXISTS orders (id SERIAL, n TEXT)"))
            await connection.execute(text("CREATE SCHEMA IF NOT EXISTS sales"))
            await connection.execute(text("CREATE TABLE IF NOT EXISTS sales.lines (n TEXT)"))
            await connection.execute(text("INSERT INTO alembic_version VALUES ('head')"))
            await connection.execute(text("INSERT INTO orders (n) VALUES ('a')"))
            await connection.execute(text("INSERT INTO sales.lines VALUES ('b')"))

        await postgres_container.reset()

        async with engine.connect() as connection:
            counts = [
                (await connection.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()  # noqa: S608
                for table in ("alembic_version", "orders", "sales.lines")
            ]
    finally:
        # The container is shared by later suites; remove the fake migration table and fixtures.
        async with engine.begin() as connection:
            await connection.execute(text("DROP TABLE IF EXISTS alembic_version, orders"))
            await connection.execute(text("DROP SCHEMA IF EXISTS sales CASCADE"))
        await engine.dispose()

    assert counts == [1, 0, 0]


async def should_restart_identities_when_postgres_is_reset(
    postgres_container: PostgresFixture,
) -> None:
    engine = create_async_engine(postgres_container.connection_string)
    try:
        async with engine.begin() as connection:
            await connection.execute(text("CREATE TABLE IF NOT EXISTS seq (id SERIAL, n TEXT)"))
            await connection.execute(text("INSERT INTO seq (n) VALUES ('a'), ('b')"))
        await postgres_container.reset()
        async with engine.begin() as connection:
            await connection.execute(text("INSERT INTO seq (n) VALUES ('c')"))
            first_id = (await connection.execute(text("SELECT id FROM seq"))).scalar_one()
    finally:
        # The container is shared by later suites; do not leave the test table behind.
        async with engine.begin() as connection:
            await connection.execute(text("DROP TABLE IF EXISTS seq"))
        await engine.dispose()

    assert first_id == 1


def should_expose_environment_when_postgres_is_running(postgres_container: PostgresFixture) -> None:
    assert postgres_container.environment() == {
        "POSTGRES_CONNECTION_STRING": postgres_container.connection_string
    }


async def should_drop_collections_when_mongo_is_reset() -> None:
    container = MongoFixture(database_name="resets")
    try:
        container.start()
    except DockerUnavailableError as error:
        pytest.skip(str(error))
    try:
        client: AsyncMongoClient = AsyncMongoClient(container.connection_string)
        try:
            await client["resets"]["a"].insert_one({"x": 1})
            await client["resets"]["b"].insert_one({"x": 2})

            await container.reset()

            assert await client["resets"].list_collection_names() == []
        finally:
            await client.close()
        assert container.environment()["MONGO_DATABASE_NAME"] == "resets"
    finally:
        container.stop()


async def should_flush_keys_when_redis_is_reset(redis_container: RedisFixture) -> None:
    client: Redis = Redis.from_url(redis_container.connection_string)
    try:
        await client.set("k", "v")

        await redis_container.reset()

        assert await client.get("k") is None
    finally:
        await client.aclose()
    assert redis_container.environment() == {
        "CACHE_REDIS__CONNECTION_URL": redis_container.connection_string
    }


async def should_purge_queued_messages_when_rabbitmq_is_reset(
    rabbitmq_container: RabbitMqFixture,
) -> None:
    connection = await aio_pika.connect_robust(rabbitmq_container.connection_string)
    try:
        channel = await connection.channel()
        queue = await channel.declare_queue("probe", durable=False)
        await channel.default_exchange.publish(aio_pika.Message(b"hello"), routing_key="probe")
        # Peek without consuming: nack with requeue puts the message back.
        before = await queue.get(no_ack=False, fail=False)
        assert before is not None
        await before.nack(requeue=True)

        await rabbitmq_container.reset()

        after = await queue.get(fail=False)
    finally:
        await connection.close()

    assert after is None


def should_fail_with_docker_error_when_image_cannot_be_started() -> None:
    broken = PostgresFixture("does-not-exist.invalid/postgres:0")

    with pytest.raises(DockerUnavailableError, match="postgres"):
        broken.start()

    assert not broken.started


def should_refuse_connection_string_when_container_is_not_started() -> None:
    for container in (PostgresFixture(), MongoFixture(), RabbitMqFixture(), RedisFixture()):
        with pytest.raises(RuntimeError, match="not started"):
            _ = container.connection_string


async def should_reject_unrequested_container_when_looking_it_up() -> None:
    shared = SharedFixture(ApplicationDefinition(create_app=FastAPI, containers=("redis",)))

    with pytest.raises(KeyError, match="postgres"):
        shared.container("postgres")
