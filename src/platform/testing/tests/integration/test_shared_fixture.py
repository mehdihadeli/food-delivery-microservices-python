import httpx

from platform_testing import SharedFixture, assert_response


async def should_see_only_seeded_data_when_first_test_writes_data(
    guest_client: httpx.AsyncClient,
) -> None:
    created = await guest_client.post("/items", json={"name": "first"})
    listed = await guest_client.get("/items")

    assert_response(created).has_status(201)
    assert_response(listed).has_json(["seeded", "first"])


async def should_see_only_seeded_data_when_second_test_writes_data(
    guest_client: httpx.AsyncClient,
) -> None:
    # Fails if the previous test's rows survived the per-test reset.
    await guest_client.post("/items", json={"name": "second"})
    listed = await guest_client.get("/items")

    assert_response(listed).has_json(["seeded", "second"])


async def should_start_counter_from_zero_when_redis_is_reset_between_tests(
    guest_client: httpx.AsyncClient,
) -> None:
    before = await guest_client.get("/created")
    await guest_client.post("/items", json={"name": "x"})
    after = await guest_client.get("/created")

    assert_response(before).has_json({"count": 0})
    assert_response(after).has_json({"count": 1})


async def should_validate_tokens_against_fake_identity_provider_when_calling_secured_routes(
    guest_client: httpx.AsyncClient, admin_client: httpx.AsyncClient, user_client: httpx.AsyncClient
) -> None:
    assert_response(await guest_client.get("/me")).has_status(401)
    assert_response(await admin_client.get("/me")).has_status(200)
    assert_response(await user_client.get("/admin")).has_status(403)
    assert_response(await admin_client.get("/admin")).has_status(200)


async def should_keep_identity_provider_working_when_server_stubs_are_reset(
    admin_client: httpx.AsyncClient,
) -> None:
    # The JWKS stub is registered again after every cleanup.
    assert_response(await admin_client.get("/me")).has_status(200)


async def should_expose_infrastructure_when_test_uses_the_shared_fixture(
    integration_test: SharedFixture,
) -> None:
    assert set(integration_test.containers) == {"postgres", "redis"}
    assert integration_test.container("postgres").connection_string.startswith(
        "postgresql+asyncpg://"
    )
    assert integration_test.http_server.url.startswith("http://127.0.0.1:")
