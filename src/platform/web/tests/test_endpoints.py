from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from dishka import Provider, Scope
from fastapi import APIRouter, FastAPI
from pydantic import BaseModel

from platform_abstractions.commands import Command
from platform_abstractions.queries import Query
from platform_core.mediator import ScopedMediator
from platform_web import (
    ApplicationBuilder,
    MinimalEndpoint,
    add_problem_details,
    discover_endpoints,
    humanize,
    map_command_endpoint,
    map_command_endpoint_with_result,
    map_minimal_endpoints,
    map_query_endpoint,
)


class CreateProductRequest(BaseModel):
    name: str


class CreateProductResponse(BaseModel):
    id: int
    name: str


class DeleteProductRequest(BaseModel):
    id: int


class ListProductsParams(BaseModel):
    search: str
    page: int = 1


@dataclass
class CreateProduct(Command[int]):
    name: str


@dataclass
class DeleteProduct(Command[None]):
    id: int


@dataclass
class ListProducts(Query[list[str]]):
    search: str
    page: int


class RecordingMediator(ScopedMediator):
    """Records requests instead of dispatching them to their handlers."""

    def __init__(self) -> None:
        self.sent: list[object] = []

    async def send(self, request: Any) -> Any:
        self.sent.append(request)
        if isinstance(request, CreateProduct):
            return 42
        if isinstance(request, ListProducts):
            return [f"{request.search}-{request.page}"]
        return None


class ProductsEndpoint(MinimalEndpoint):
    group_name = "Products"

    def map_endpoint(self, router: APIRouter) -> None:
        map_command_endpoint_with_result(
            router,
            "/products",
            request_model=CreateProductRequest,
            to_command=lambda request: CreateProduct(name=request.name),
            response_model=CreateProductResponse,
            to_response=lambda result: CreateProductResponse(id=result, name="created"),
            status_code=201,
            get_id=lambda result: result,
        )
        map_command_endpoint(
            router,
            "/products",
            method="DELETE",
            request_model=DeleteProductRequest,
            to_command=lambda request: DeleteProduct(id=request.id),
        )
        map_query_endpoint(
            router,
            "/products",
            params_model=ListProductsParams,
            to_query=lambda params: ListProducts(search=params.search, page=params.page),
            response_model=list[str],
        )


def create_app(mediator: RecordingMediator) -> FastAPI:
    app = FastAPI()
    add_problem_details(app)
    builder = ApplicationBuilder(app)
    provider = Provider(scope=Scope.APP)
    provider.provide(lambda: mediator, provides=ScopedMediator)
    builder.add_providers(provider)
    map_minimal_endpoints(app, [ProductsEndpoint()])
    builder.build_container()
    return app


def client_for(app: FastAPI) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.parametrize(
    ("identifier", "expected"),
    [
        ("CreateProduct", "Create product"),
        ("GetHTTPStatus", "Get HTTP status"),
        ("list_all_products", "List all products"),
        ("", ""),
    ],
)
def should_humanize_identifier_when_name_is_pascal_or_snake_case(
    identifier: str, expected: str
) -> None:
    assert humanize(identifier) == expected


async def should_return_created_with_location_when_command_returns_result() -> None:
    mediator = RecordingMediator()
    async with client_for(create_app(mediator)) as client:
        response = await client.post("/api/v1/products", json={"name": "tea"})

    assert response.status_code == 201
    assert response.headers["location"] == "http://test/api/v1/products/42"
    assert response.json() == {"id": 42, "name": "created"}
    assert mediator.sent == [CreateProduct(name="tea")]


async def should_return_no_content_when_command_has_no_result() -> None:
    mediator = RecordingMediator()
    async with client_for(create_app(mediator)) as client:
        response = await client.request("DELETE", "/api/v1/products", json={"id": 5})

    assert response.status_code == 204
    assert response.content == b""
    assert mediator.sent == [DeleteProduct(id=5)]


async def should_bind_query_string_when_query_endpoint_is_called() -> None:
    async with client_for(create_app(RecordingMediator())) as client:
        response = await client.get("/api/v1/products", params={"search": "tea", "page": 3})

    assert response.status_code == 200
    assert response.json() == ["tea-3"]


async def should_return_problem_when_request_body_is_invalid() -> None:
    async with client_for(create_app(RecordingMediator())) as client:
        response = await client.post("/api/v1/products", json={})

    assert response.status_code == 400
    assert response.headers["content-type"] == "application/problem+json"


async def should_use_humanized_summary_and_tag_when_openapi_is_generated() -> None:
    async with client_for(create_app(RecordingMediator())) as client:
        schema = (await client.get("/openapi.json")).json()

    post = schema["paths"]["/api/v1/products"]["post"]
    assert post["summary"] == "Create product request"
    assert post["tags"] == ["Products"]


def should_fail_when_endpoint_has_no_group_name() -> None:
    class Nameless(MinimalEndpoint):
        def map_endpoint(self, router: APIRouter) -> None: ...

    with pytest.raises(ValueError, match="group_name"):
        map_minimal_endpoints(FastAPI(), [Nameless()])


def should_discover_concrete_endpoints_when_package_is_scanned(
    tmp_path, monkeypatch: pytest.MonkeyPatch, write_package: Callable[..., None]
) -> None:
    write_package(
        tmp_path,
        "discover_endpoints_pkg",
        {
            "a.py": (
                "from platform_web import MinimalEndpoint\n"
                "class A(MinimalEndpoint):\n"
                "    group_name = 'A'\n"
                "    def map_endpoint(self, router): ...\n"
            ),
            "sub/__init__.py": "",
            "sub/b.py": (
                "from platform_web import MinimalEndpoint\n"
                "class B(MinimalEndpoint):\n"
                "    group_name = 'B'\n"
                "    def map_endpoint(self, router): ...\n"
                "class Abstract(MinimalEndpoint):\n"
                "    pass\n"
            ),
        },
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    endpoints = discover_endpoints("discover_endpoints_pkg")

    assert sorted(type(endpoint).__name__ for endpoint in endpoints) == ["A", "B"]
