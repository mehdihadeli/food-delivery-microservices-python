"""Registers the OpenAPI documents, Swagger UI and Scalar; UIs are Development-only."""

from typing import Any, TypedDict

from fastapi import FastAPI
from fastapi.openapi.docs import get_swagger_ui_html, get_swagger_ui_oauth2_redirect_html
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from scalar_fastapi import OpenAPISource, Theme, get_scalar_api_reference

from platform_openapi.documents import build_openapi_document
from platform_openapi.options import OpenApiOptions, SecurityUiMode
from platform_openapi.versions import ApiVersionDescription, describe_api_versions
from platform_web.environments import current_environment, is_development
from platform_web.versioning import VersioningOptions


#: Pass to ``FastAPI(**DOCS_DISABLED)`` so the built-in unversioned docs never leak.
class _DocsDisabled(TypedDict):
    openapi_url: None
    docs_url: None
    redoc_url: None


DOCS_DISABLED = _DocsDisabled(openapi_url=None, docs_url=None, redoc_url=None)
SWAGGER_PATH = "/swagger"
SWAGGER_REDIRECT_PATH = "/swagger/oauth2-redirect"
SCALAR_PATH = "/scalar"


def document_path(group_name: str) -> str:
    return f"/openapi/{group_name}.json"


def use_openapi(
    app: FastAPI,
    *,
    options: OpenApiOptions | None = None,
    versioning: VersioningOptions | None = None,
    environment: str | None = None,
) -> list[ApiVersionDescription]:
    """Maps ``/`` always; documents, Swagger UI and Scalar only in Development.

    Returns the versions that were documented (empty outside Development).
    """
    if app.openapi_url or app.docs_url or app.redoc_url:
        message = "Create the app with FastAPI(**DOCS_DISABLED); use_openapi serves the docs."
        raise ValueError(message)
    options = options or OpenApiOptions()

    @app.get("/", include_in_schema=False)
    async def root() -> PlainTextResponse:
        return PlainTextResponse(f"{options.title or app.title} is started.")

    if not is_development(environment or current_environment()):
        return []

    descriptions = describe_api_versions(app, versioning)
    cache: dict[str, dict[str, Any]] = {}

    for description in descriptions:
        _map_document(app, description, options, cache)

    _map_swagger(app, descriptions, options)
    _map_scalar(app, descriptions, options)
    return descriptions


def _map_document(
    app: FastAPI,
    description: ApiVersionDescription,
    options: OpenApiOptions,
    cache: dict[str, dict[str, Any]],
) -> None:
    @app.get(document_path(description.group_name), include_in_schema=False)
    async def document() -> JSONResponse:
        # Built lazily so routes added after use_openapi are still documented.
        if description.group_name not in cache:
            cache[description.group_name] = build_openapi_document(app, description, options)
        return JSONResponse(cache[description.group_name])


def _map_swagger(
    app: FastAPI, descriptions: list[ApiVersionDescription], options: OpenApiOptions
) -> None:
    title = options.title or app.title
    urls = [
        {"url": document_path(d.group_name), "name": d.group_name.upper()}
        for d in reversed(descriptions)
    ]
    parameters: dict[str, Any] = {"urls": urls, "urls.primaryName": urls[0]["name"]}
    init_oauth: dict[str, Any] | None = None
    if options.security_ui_mode is SecurityUiMode.OAUTH2 and options.oauth.client_id:
        init_oauth = {
            "clientId": options.oauth.client_id,
            "scopes": " ".join(options.oauth.openapi_scopes),
            "usePkceWithAuthorizationCodeGrant": True,
        }

    @app.get(SWAGGER_PATH, include_in_schema=False)
    async def swagger() -> HTMLResponse:
        return get_swagger_ui_html(
            openapi_url=urls[0]["url"],
            title=f"{title} - Swagger UI",
            oauth2_redirect_url=SWAGGER_REDIRECT_PATH,
            init_oauth=init_oauth,
            swagger_ui_parameters=parameters,
        )

    @app.get(SWAGGER_REDIRECT_PATH, include_in_schema=False)
    async def swagger_redirect() -> HTMLResponse:
        return get_swagger_ui_oauth2_redirect_html()


def _map_scalar(
    app: FastAPI, descriptions: list[ApiVersionDescription], options: OpenApiOptions
) -> None:
    title = options.title or app.title
    sources = [
        OpenAPISource(
            title=d.group_name.upper(),
            slug=d.group_name,
            url=document_path(d.group_name),
            default=index == len(descriptions) - 1,
        )
        for index, d in enumerate(descriptions)
    ]

    @app.get(SCALAR_PATH, include_in_schema=False)
    async def scalar() -> HTMLResponse:
        return get_scalar_api_reference(
            title=f"{title} - Scalar",
            sources=sources,
            theme=Theme.BLUE_PLANET,
            with_default_fonts=False,
        )
