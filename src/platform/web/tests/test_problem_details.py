import json
from http import HTTPStatus

import httpx
import pytest
from fastapi import FastAPI
from pydantic import BaseModel

from platform_core.exceptions import ConflictException, NotFoundException, ValidationException
from platform_web import (
    PROBLEM_MEDIA_TYPE,
    ProblemDetails,
    ProblemDetailsFactory,
    ProblemDetailsMiddleware,
    add_problem_details,
    conflict_problem,
    forbidden_problem,
    internal_problem,
    not_found_problem,
    problem_response,
    problem_responses,
    unauthorized_problem,
)


class Payload(BaseModel):
    name: str
    price: int


class FailingMapper:
    def get_mapped_status_code(self, exception: BaseException) -> int | None:
        return HTTPStatus.IM_A_TEAPOT if isinstance(exception, KeyError) else None


def create_app(*, environment: str = "Production") -> FastAPI:
    app = FastAPI()
    add_problem_details(app, mappers=[FailingMapper()], environment=environment)

    @app.get("/not-found")
    async def not_found() -> None:
        message = "Product 7 not found"
        raise NotFoundException(message)

    @app.get("/conflict")
    async def conflict() -> None:
        message = "Already exists"
        raise ConflictException(message, errors=["sku: duplicated"])

    @app.get("/invalid")
    async def invalid() -> None:
        message = "Invalid"
        raise ValidationException(message, errors=["a", "b"])

    @app.get("/value-error")
    async def value_error() -> None:
        message = "bad value"
        raise ValueError(message)

    @app.get("/boom")
    async def boom() -> None:
        message = "secret connection string"
        raise RuntimeError(message)

    @app.get("/mapped")
    async def mapped() -> None:
        key = "x"
        raise KeyError(key)

    @app.get("/downstream")
    async def downstream() -> None:
        request = httpx.Request("GET", "http://svc/x")
        message = "bad gateway"
        raise httpx.HTTPStatusError(
            message, request=request, response=httpx.Response(502, request=request)
        )

    @app.post("/payload")
    async def payload(body: Payload) -> Payload:
        return body

    return app


def client_for(app: FastAPI) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def should_translate_custom_exception_when_route_raises_it() -> None:
    async with client_for(create_app()) as client:
        response = await client.get("/not-found")

    body = response.json()
    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM_MEDIA_TYPE
    assert body["title"] == "NotFoundException"
    assert body["detail"] == "Product 7 not found"
    assert body["instance"] == "GET /not-found"
    assert body["status"] == 404
    assert body["type"].endswith("#section-15.5.5")
    assert len(body["traceId"]) >= 32
    assert "stackTrace" not in body


async def should_include_errors_when_exception_carries_them() -> None:
    async with client_for(create_app()) as client:
        conflict = await client.get("/conflict")
        invalid = await client.get("/invalid")

    assert conflict.status_code == 409
    assert conflict.json()["errors"] == ["sku: duplicated"]
    assert invalid.status_code == 400
    assert invalid.json()["errors"] == ["a", "b"]


async def should_return_bad_request_when_value_error_is_raised() -> None:
    async with client_for(create_app()) as client:
        response = await client.get("/value-error")

    assert response.status_code == 400
    assert response.json()["detail"] == "bad value"


async def should_hide_message_when_unhandled_error_occurs_outside_development() -> None:
    async with client_for(create_app()) as client:
        response = await client.get("/boom")

    body = response.json()
    assert response.status_code == 500
    assert "secret" not in response.text
    assert body["title"] == "Internal Server Error"
    assert body["detail"] == "An unexpected error occurred."


async def should_expose_message_and_stack_trace_when_environment_is_development() -> None:
    async with client_for(create_app(environment="Development")) as client:
        response = await client.get("/boom")

    body = response.json()
    assert response.status_code == 500
    assert body["title"] == "RuntimeError"
    assert body["detail"] == "secret connection string"
    assert "RuntimeError" in body["stackTrace"]


async def should_prefer_custom_mapper_when_it_recognises_exception() -> None:
    async with client_for(create_app()) as client:
        response = await client.get("/mapped")

    assert response.status_code == 418


async def should_use_remote_status_when_downstream_call_fails() -> None:
    async with client_for(create_app()) as client:
        response = await client.get("/downstream")

    assert response.status_code == 502


async def should_return_problem_with_errors_when_request_validation_fails() -> None:
    async with client_for(create_app()) as client:
        response = await client.post("/payload", json={"name": "x"})

    body = response.json()
    assert response.status_code == 400
    assert response.headers["content-type"] == PROBLEM_MEDIA_TYPE
    assert body["detail"] == "One or more validation errors occurred."
    assert any("price" in error for error in body["errors"])


async def should_return_problem_when_route_does_not_exist() -> None:
    async with client_for(create_app()) as client:
        response = await client.get("/missing")

    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM_MEDIA_TYPE
    assert response.json()["title"] == "Not Found"


async def should_still_return_success_when_no_exception_is_raised() -> None:
    async with client_for(create_app()) as client:
        response = await client.post("/payload", json={"name": "x", "price": 3})

    assert response.status_code == 200
    assert response.json() == {"name": "x", "price": 3}


@pytest.mark.parametrize(
    ("factory", "status"),
    [
        (not_found_problem, 404),
        (conflict_problem, 409),
        (unauthorized_problem, 401),
        (forbidden_problem, 403),
        (internal_problem, 500),
    ],
)
def should_build_problem_response_when_helper_is_called(factory, status: int) -> None:
    response = factory("details")

    body = json.loads(bytes(response.body))
    assert response.status_code == status
    assert body["detail"] == "details"
    assert body["status"] == status


def should_add_extensions_and_headers_when_building_custom_problem() -> None:
    response = problem_response(
        429, title="Slow down", extensions={"traceId": "abc"}, headers={"Retry-After": "3"}
    )

    assert response.headers["retry-after"] == "3"
    assert json.loads(bytes(response.body))["traceId"] == "abc"


def should_document_problem_responses_when_building_openapi_entries() -> None:
    docs = problem_responses({404: "Not found"})

    assert docs[404]["model"] is ProblemDetails
    assert docs[404]["description"] == "Not found"
    assert docs[404]["content"]["application/problem+json"] == {
        "schema": {"$ref": "#/components/schemas/ProblemDetails"}
    }


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (httpx.ReadTimeout("slow"), 504),
        (httpx.ConnectError("refused"), 502),
        (RuntimeError("other"), 500),
    ],
)
def should_map_downstream_failures_when_using_default_mapper(error: Exception, status: int) -> None:
    factory = ProblemDetailsFactory()

    assert factory.status_code_for(error) == status


async def should_reraise_when_response_already_started() -> None:
    sent: list[str] = []

    async def failing_app(scope, receive, send) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        message = "late failure"
        raise RuntimeError(message)

    async def receive() -> dict[str, str]:
        return {"type": "http.request"}

    async def send(message) -> None:
        sent.append(message["type"])

    middleware = ProblemDetailsMiddleware(failing_app, factory=ProblemDetailsFactory())

    with pytest.raises(RuntimeError, match="late failure"):
        await middleware({"type": "http", "method": "GET", "path": "/"}, receive, send)

    assert sent == ["http.response.start"]
