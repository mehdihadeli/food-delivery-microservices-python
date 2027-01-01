"""Minimal-API style endpoints: self-registering endpoint classes and command/query mapping helpers.

An endpoint class declares its group, URL template and version and maps its routes on the
``APIRouter`` it is handed. ``map_command_endpoint`` / ``map_query_endpoint`` bind a request model
to the ``ScopedMediator`` (resolved through dishka) so an endpoint stays a few lines.
"""

import importlib
import inspect
import pkgutil
import re
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Callable, Iterable
from logging import getLogger
from types import ModuleType
from typing import Annotated, Any, ClassVar

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Body, Depends, FastAPI, Query, Request, Response
from pydantic import BaseModel

from platform_abstractions.commands import Command
from platform_abstractions.queries import Query as QueryRequest
from platform_core.mediator import ScopedMediator
from platform_web.versioning import (
    ApiVersion,
    VersioningOptions,
    create_version_dependency,
    versioned_prefix,
)

logger = getLogger(__name__)

_WORD_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_CREATED = 201
_NO_CONTENT = 204


def humanize(identifier: str) -> str:
    """``CreateProduct`` becomes ``Create product``; acronyms keep their case."""
    words = _WORD_BOUNDARY.sub(" ", identifier.replace("_", " ")).split()
    if not words:
        return identifier
    humanized = [words[0][:1].upper() + words[0][1:]]
    humanized.extend(
        word if word.isupper() and len(word) > 1 else word.lower() for word in words[1:]
    )
    return " ".join(humanized)


class MinimalEndpoint(ABC):
    """A group of related routes.

    Attributes:
        group_name: OpenAPI tag and the key endpoints of one API are grouped by.
        prefix_route: URL prefix; ``{version}`` becomes ``v1``, ``v1.1`` ...
        version: API version the routes belong to.
    """

    group_name: ClassVar[str]
    prefix_route: ClassVar[str] = "/api/{version}"
    version: ClassVar[ApiVersion] = ApiVersion(1)

    @abstractmethod
    def map_endpoint(self, router: APIRouter) -> None:
        """Adds the routes to ``router`` (already prefixed, tagged and version-checked)."""


def discover_endpoints(*packages: ModuleType | str) -> list[MinimalEndpoint]:
    """Imports every module of ``packages`` and instantiates each concrete endpoint class found."""
    endpoints: list[MinimalEndpoint] = []
    seen: set[type[MinimalEndpoint]] = set()
    for package in packages:
        root = importlib.import_module(package) if isinstance(package, str) else package
        modules = [root]
        if hasattr(root, "__path__"):
            modules.extend(
                importlib.import_module(info.name)
                for info in pkgutil.walk_packages(root.__path__, prefix=f"{root.__name__}.")
            )
        for module in modules:
            for _, candidate in inspect.getmembers(module, inspect.isclass):
                if (
                    issubclass(candidate, MinimalEndpoint)
                    and not inspect.isabstract(candidate)
                    and candidate.__module__ == module.__name__
                    and candidate not in seen
                ):
                    seen.add(candidate)
                    endpoints.append(candidate())
    logger.debug("Discovered %d endpoints", len(endpoints))
    return endpoints


def map_minimal_endpoints(
    app: FastAPI,
    endpoints: Iterable[MinimalEndpoint],
    options: VersioningOptions | None = None,
) -> None:
    """Mounts every endpoint on its group/version router and reports the supported versions."""
    options = options or VersioningOptions()
    endpoint_list = list(endpoints)
    group_versions: dict[str, set[ApiVersion]] = defaultdict(set)
    for endpoint in endpoint_list:
        group_versions[_group_of(endpoint)].add(endpoint.version)

    routers: dict[tuple[str, str, ApiVersion], APIRouter] = {}
    for endpoint in endpoint_list:
        group = _group_of(endpoint)
        key = (group, endpoint.prefix_route, endpoint.version)
        router = routers.get(key)
        if router is None:
            router = APIRouter(
                prefix=versioned_prefix(endpoint.prefix_route, endpoint.version),
                tags=[group],
                route_class=DishkaRoute,
                dependencies=[
                    Depends(
                        create_version_dependency(
                            version=endpoint.version,
                            supported=group_versions[group],
                            options=options,
                        )
                    )
                ],
            )
            routers[key] = router
        endpoint.map_endpoint(router)

    for router in routers.values():
        app.include_router(router)


def _group_of(endpoint: MinimalEndpoint) -> str:
    group = getattr(endpoint, "group_name", None)
    if not group:
        message = f"{type(endpoint).__name__} must define group_name."
        raise ValueError(message)
    return group


def map_command_endpoint[TRequest: BaseModel](  # noqa: PLR0913
    router: APIRouter,
    pattern: str,
    *,
    request_model: type[TRequest],
    to_command: Callable[[TRequest], Command[None]],
    method: str = "POST",
    summary: str | None = None,
    description: str | None = None,
    responses: dict[int | str, dict[str, Any]] | None = None,
) -> None:
    """A command without a result: body -> command -> ``204 No Content``."""

    async def handle(
        request: Annotated[request_model, Body()],  # ty: ignore[invalid-type-form]
        mediator: FromDishka[ScopedMediator],
    ) -> Response:
        await mediator.send(to_command(request))
        return Response(status_code=_NO_CONTENT)

    router.add_api_route(
        pattern,
        handle,
        methods=[method],
        status_code=_NO_CONTENT,
        response_class=Response,
        name=request_model.__name__,
        summary=summary or humanize(request_model.__name__),
        description=description,
        responses=responses,
    )


def map_command_endpoint_with_result[TRequest: BaseModel, TResult, TResponse](  # noqa: PLR0913
    router: APIRouter,
    pattern: str,
    *,
    request_model: type[TRequest],
    to_command: Callable[[TRequest], Command[TResult]],
    response_model: type[TResponse],
    to_response: Callable[[TResult], TResponse],
    status_code: int = 200,
    get_id: Callable[[TResult], object] | None = None,
    method: str = "POST",
    summary: str | None = None,
    description: str | None = None,
    responses: dict[int | str, dict[str, Any]] | None = None,
) -> None:
    """A command with a result: body -> command -> mapped response.

    With ``status_code=201`` and ``get_id`` the ``Location`` header is ``<request url>/<id>``.
    """

    async def handle(
        request: Annotated[request_model, Body()],  # ty: ignore[invalid-type-form]
        http_request: Request,
        http_response: Response,
        mediator: FromDishka[ScopedMediator],
    ) -> Any:  # noqa: ANN401
        result = await mediator.send(to_command(request))
        if status_code == _CREATED and get_id is not None:
            base = str(http_request.url.replace(query="", fragment="")).rstrip("/")
            http_response.headers["Location"] = f"{base}/{get_id(result)}"
        return to_response(result)

    router.add_api_route(
        pattern,
        handle,
        methods=[method],
        status_code=status_code,
        response_model=response_model,
        name=request_model.__name__,
        summary=summary or humanize(request_model.__name__),
        description=description,
        responses=responses,
    )


def map_query_endpoint[TParams: BaseModel, TResult, TResponse](  # noqa: PLR0913
    router: APIRouter,
    pattern: str,
    *,
    params_model: type[TParams],
    to_query: Callable[[TParams], QueryRequest[TResult]],
    response_model: type[TResponse],
    to_response: Callable[[TResult], TResponse] | None = None,
    summary: str | None = None,
    description: str | None = None,
    responses: dict[int | str, dict[str, Any]] | None = None,
) -> None:
    """A ``GET`` whose query string is bound to ``params_model`` and sent through the mediator."""

    async def handle(
        params: Annotated[params_model, Query()],  # ty: ignore[invalid-type-form]
        mediator: FromDishka[ScopedMediator],
    ) -> Any:  # noqa: ANN401
        result = await mediator.send(to_query(params))
        return to_response(result) if to_response is not None else result

    router.add_api_route(
        pattern,
        handle,
        methods=["GET"],
        response_model=response_model,
        name=params_model.__name__,
        summary=summary or humanize(params_model.__name__),
        description=description,
        responses=responses,
    )
