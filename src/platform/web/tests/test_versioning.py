from datetime import UTC, datetime

import httpx
import pytest
from fastapi import APIRouter, FastAPI, Request

from platform_web import (
    ApiVersion,
    MinimalEndpoint,
    SunsetPolicy,
    VersioningOptions,
    add_problem_details,
    get_requested_api_version,
    map_minimal_endpoints,
)


class ProductsV1(MinimalEndpoint):
    group_name = "Products"
    version = ApiVersion(1)

    def map_endpoint(self, router: APIRouter) -> None:
        @router.get("/products")
        async def products(request: Request) -> dict[str, str]:
            return {"version": str(get_requested_api_version(request, VersioningOptions()))}


class ProductsV2(MinimalEndpoint):
    group_name = "Products"
    version = ApiVersion(2)

    def map_endpoint(self, router: APIRouter) -> None:
        @router.get("/products")
        async def products() -> dict[str, str]:
            return {"version": "2"}


def create_app(options: VersioningOptions) -> FastAPI:
    app = FastAPI()
    add_problem_details(app)
    map_minimal_endpoints(app, [ProductsV1(), ProductsV2()], options)
    return app


def client_for(app: FastAPI) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1", ApiVersion(1, 0)),
        ("1.0", ApiVersion(1, 0)),
        ("v2", ApiVersion(2, 0)),
        ("V1.5", ApiVersion(1, 5)),
    ],
)
def should_parse_version_when_text_is_valid(text: str, expected: ApiVersion) -> None:
    assert ApiVersion.parse(text) == expected


def should_reject_version_when_text_is_invalid() -> None:
    with pytest.raises(ValueError, match="not a valid API version"):
        ApiVersion.parse("one")


def should_format_url_segment_when_minor_is_present_or_not() -> None:
    assert ApiVersion(1).url_segment == "v1"
    assert ApiVersion(1, 1).url_segment == "v1.1"
    assert str(ApiVersion(2)) == "2.0"


async def should_route_by_url_segment_and_report_versions_when_called() -> None:
    async with client_for(create_app(VersioningOptions())) as client:
        v1 = await client.get("/api/v1/products")
        v2 = await client.get("/api/v2/products")

    assert v1.json() == {"version": "1.0"}
    assert v2.json() == {"version": "2"}
    assert v1.headers["api-supported-versions"] == "1.0, 2.0"
    assert "api-deprecated-versions" not in v1.headers


async def should_report_deprecated_versions_when_configured() -> None:
    options = VersioningOptions(deprecated_versions=["1.0"])
    async with client_for(create_app(options)) as client:
        response = await client.get("/api/v1/products")

    assert response.headers["api-deprecated-versions"] == "1.0"


async def should_not_report_versions_when_reporting_is_disabled() -> None:
    async with client_for(create_app(VersioningOptions(report_api_versions=False))) as client:
        response = await client.get("/api/v1/products")

    assert "api-supported-versions" not in response.headers


async def should_add_sunset_headers_when_policy_exists_for_version() -> None:
    policy = SunsetPolicy(
        version="1.0",
        sunset_date=datetime(2030, 1, 1, tzinfo=UTC),
        link_url="https://docs.example/sunset",
        link_title="Policy",
    )
    async with client_for(create_app(VersioningOptions(sunset_policies=[policy]))) as client:
        sunset = await client.get("/api/v1/products")
        other = await client.get("/api/v2/products")

    assert sunset.headers["sunset"] == "Tue, 01 Jan 2030 00:00:00 GMT"
    assert sunset.headers["link"] == (
        '<https://docs.example/sunset>; rel="sunset"; type="text/html"; title="Policy"'
    )
    assert "sunset" not in other.headers


async def should_accept_matching_header_version_when_it_agrees_with_url() -> None:
    async with client_for(create_app(VersioningOptions())) as client:
        response = await client.get("/api/v1/products", headers={"api-version": "1.0"})

    assert response.status_code == 200


async def should_reject_when_header_version_conflicts_with_url() -> None:
    async with client_for(create_app(VersioningOptions())) as client:
        response = await client.get("/api/v1/products", headers={"api-version": "2.0"})

    assert response.status_code == 400
    assert "does not match" in response.json()["errors"][0]


async def should_reject_when_query_version_is_malformed() -> None:
    async with client_for(create_app(VersioningOptions())) as client:
        response = await client.get("/api/v1/products?api-version=abc")

    assert response.status_code == 400
