"""Builds one OpenAPI document per API version and applies the platform conventions."""

from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from fastapi.routing import iter_route_contexts

from platform_abstractions.messages import MessageHeaders
from platform_openapi.options import OpenApiOptions, SecurityUiMode
from platform_openapi.versions import ApiVersionDescription, build_description, route_version

OAUTH2_SCHEME = "oauth2"
API_KEY_SCHEME = "ApiKey"
BEARER_SCHEME = "Bearer"
API_KEY_HEADER = "X-API-KEY"
CORRELATION_ID_EXAMPLE = "123e4567-e89b-12d3-a456-426614174000"
_HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}


def security_scheme(options: OpenApiOptions) -> tuple[str, dict[str, Any]]:
    """The single security scheme (name, definition) for the configured UI mode."""
    match options.security_ui_mode:
        case SecurityUiMode.API_KEY:
            return API_KEY_SCHEME, {
                "type": "apiKey",
                "in": "header",
                "name": API_KEY_HEADER,
                "description": "API key passed in the X-API-KEY header.",
            }
        case SecurityUiMode.JWT:
            return BEARER_SCHEME, {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "JWT",
                "description": "JWT access token.",
            }
        case SecurityUiMode.OAUTH2:
            oauth = options.oauth
            scopes = {scope: f"Access to {scope}" for scope in oauth.openapi_scopes}
            authorization_url = oauth.resolved_authorization_url()
            token_url = oauth.resolved_token_url()
            flows: dict[str, Any] = {}
            if authorization_url:
                flows["implicit"] = {"authorizationUrl": authorization_url, "scopes": scopes}
            if authorization_url and token_url:
                flows["authorizationCode"] = {
                    "authorizationUrl": authorization_url,
                    "tokenUrl": token_url,
                    "scopes": scopes,
                }
            return OAUTH2_SCHEME, {"type": "oauth2", "flows": flows}


def _correlation_parameter() -> dict[str, Any]:
    return {
        "name": MessageHeaders.CORRELATION_ID,
        "in": "header",
        "required": False,
        "description": "Correlates the request with logs, traces and messages.",
        "schema": {"type": "string", "format": "uuid", "example": CORRELATION_ID_EXAMPLE},
    }


def _transform_operation(
    operation: dict[str, Any],
    *,
    scheme_name: str,
    options: OpenApiOptions,
    deprecated: bool,
) -> None:
    if deprecated:
        operation["deprecated"] = True

    if options.add_correlation_id_header:
        parameters = operation.setdefault("parameters", [])
        if not any(p.get("name") == MessageHeaders.CORRELATION_ID for p in parameters):
            parameters.append(_correlation_parameter())

    if not operation.get("security"):
        return
    responses = operation.setdefault("responses", {})
    responses.setdefault("401", {"description": "Unauthorized"})
    responses.setdefault("403", {"description": "Forbidden"})
    scopes = options.oauth.scopes if options.security_ui_mode is SecurityUiMode.OAUTH2 else []
    operation["security"] = [{scheme_name: list(scopes)}]


def build_info(
    app: FastAPI, description: ApiVersionDescription, options: OpenApiOptions
) -> dict[str, Any]:
    """The ``info`` block shared by the OpenAPI and AsyncAPI documents."""
    info: dict[str, Any] = {
        "title": options.title or app.title,
        "version": str(description.api_version),
        "description": build_description(description, options.description or app.description),
        "license": {"name": options.license_name, "url": options.license_url},
    }
    contact = {
        key: value
        for key, value in {
            "name": options.author_name,
            "url": options.author_url,
            "email": options.author_email,
        }.items()
        if value
    }
    if contact:
        info["contact"] = contact
    return info


def build_openapi_document(
    app: FastAPI,
    description: ApiVersionDescription,
    options: OpenApiOptions,
) -> dict[str, Any]:
    """The OpenAPI document of one version.

    Pydantic already renders enums, nullable types and defaults, so the .NET schema
    transformers for those have no counterpart here.
    """
    routes = [
        route
        for route in iter_route_contexts(app.routes)
        if (version := route_version(route)) is None or version == description.api_version
    ]
    info = build_info(app, description, options)
    document = get_openapi(
        title=info["title"],
        version=info["version"],
        openapi_version=app.openapi_version,
        description=info["description"],
        routes=routes,
        tags=app.openapi_tags,
        servers=app.servers,
        contact=info.get("contact"),
        license_info=info["license"],
    )

    scheme_name, scheme = security_scheme(options)
    document.setdefault("components", {})["securitySchemes"] = {scheme_name: scheme}
    for path_item in document.get("paths", {}).values():
        for method, operation in path_item.items():
            if method in _HTTP_METHODS:
                _transform_operation(
                    operation,
                    scheme_name=scheme_name,
                    options=options,
                    deprecated=description.is_deprecated,
                )
    return document
