"""Serves an AsyncAPI document and viewer (Saunter's counterpart); Development only."""

from collections.abc import Callable
from html import escape
from typing import Any

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

from platform_openapi.documents import build_info
from platform_openapi.options import OpenApiOptions
from platform_openapi.versions import ApiVersionDescription
from platform_web.environments import current_environment, is_development

ASYNC_API_JSON_PATH = "/asyncapi.json"
ASYNC_API_UI_PATH = "/asyncapi"
_VIEWER = """<!doctype html>
<html><head><meta charset="utf-8"><title>{title}</title>
<link rel="stylesheet" href="https://unpkg.com/@asyncapi/react-component@latest/styles/default.min.css">
</head><body><div id="asyncapi"></div>
<script src="https://unpkg.com/@asyncapi/react-component@latest/browser/standalone/index.js"></script>
<script>
fetch("{schema_url}").then(r => r.json()).then(schema =>
  AsyncApiStandalone.render({{schema, config: {{show: {{sidebar: true}}}}}},
  document.getElementById("asyncapi")));
</script></body></html>"""


def use_async_api(
    app: FastAPI,
    document_factory: Callable[[], dict[str, Any]],
    *,
    description: ApiVersionDescription,
    options: OpenApiOptions | None = None,
    environment: str | None = None,
) -> bool:
    """Exposes the AsyncAPI document produced by ``document_factory`` (e.g. FastStream's).

    The ``info`` block is filled from the same options as the OpenAPI documents.
    Returns whether the routes were mapped.
    """
    if not is_development(environment or current_environment()):
        return False
    options = options or OpenApiOptions()

    @app.get(ASYNC_API_JSON_PATH, include_in_schema=False)
    async def async_api_document() -> JSONResponse:
        document = dict(document_factory())
        document["info"] = {**document.get("info", {}), **build_info(app, description, options)}
        return JSONResponse(document)

    @app.get(ASYNC_API_UI_PATH, include_in_schema=False)
    async def async_api_ui() -> HTMLResponse:
        title = escape(f"{options.title or app.title} - AsyncAPI")
        return HTMLResponse(_VIEWER.format(title=title, schema_url=ASYNC_API_JSON_PATH))

    return True
