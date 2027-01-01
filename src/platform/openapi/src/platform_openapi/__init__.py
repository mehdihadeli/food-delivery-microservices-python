"""Versioned OpenAPI documents with Swagger UI, Scalar and security schemes for FastAPI."""

from platform_openapi.async_api import ASYNC_API_JSON_PATH, ASYNC_API_UI_PATH, use_async_api
from platform_openapi.documents import build_info, build_openapi_document, security_scheme
from platform_openapi.options import OAuthDocsOptions, OpenApiOptions, SecurityUiMode
from platform_openapi.setup import DOCS_DISABLED, document_path, use_openapi
from platform_openapi.versions import (
    ApiVersionDescription,
    build_description,
    describe_api_versions,
    route_version,
)

__all__ = [
    "ASYNC_API_JSON_PATH",
    "ASYNC_API_UI_PATH",
    "DOCS_DISABLED",
    "ApiVersionDescription",
    "OAuthDocsOptions",
    "OpenApiOptions",
    "SecurityUiMode",
    "build_description",
    "build_info",
    "build_openapi_document",
    "describe_api_versions",
    "document_path",
    "route_version",
    "security_scheme",
    "use_async_api",
    "use_openapi",
]
