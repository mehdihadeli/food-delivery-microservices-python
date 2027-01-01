from datetime import UTC, datetime
from typing import Annotated, Any

import httpx
import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.security import OAuth2PasswordBearer

from platform_openapi import (
    ASYNC_API_JSON_PATH,
    DOCS_DISABLED,
    OAuthDocsOptions,
    OpenApiOptions,
    SecurityUiMode,
    build_description,
    build_openapi_document,
    describe_api_versions,
    security_scheme,
    use_async_api,
    use_openapi,
)
from platform_web import (
    ApiVersion,
    MinimalEndpoint,
    SunsetPolicy,
    VersioningOptions,
    map_minimal_endpoints,
)

oauth_scheme = OAuth2PasswordBearer(tokenUrl="token")


class ListProducts(MinimalEndpoint):
    group_name = "Products"
    version = ApiVersion(1)

    def map_endpoint(self, router: APIRouter) -> None:
        @router.get("/products", name="list_products")
        async def list_products() -> list[str]:
            return []

        @router.get("/secure", name="secure")
        async def secure(token: Annotated[str, Depends(oauth_scheme)]) -> str:
            return token


class ListProductsV2(MinimalEndpoint):
    group_name = "Products"
    version = ApiVersion(2)

    def map_endpoint(self, router: APIRouter) -> None:
        @router.get("/products", name="list_products_v2")
        async def list_products() -> list[str]:
            return ["a"]


VERSIONING = VersioningOptions(
    deprecated_versions=["1.0"],
    sunset_policies=[
        SunsetPolicy(
            version="1.0",
            sunset_date=datetime(2030, 1, 1, tzinfo=UTC),
            link_url="https://example.test/migrate",
            link_title="Migration guide",
        )
    ],
)
OPTIONS = OpenApiOptions(
    title="Shop",
    author_name="Team",
    security_ui_mode=SecurityUiMode.OAUTH2,
    oauth=OAuthDocsOptions(
        authority="http://kc/realms/shop/", scopes=["shop.read"], openapi_scopes=["shop.read"]
    ),
)


def create_app(environment: str = "Development") -> FastAPI:
    app = FastAPI(title="Shop", **DOCS_DISABLED)
    map_minimal_endpoints(app, [ListProducts(), ListProductsV2()], VERSIONING)
    use_openapi(app, options=OPTIONS, versioning=VERSIONING, environment=environment)
    return app


async def get(app: FastAPI, path: str) -> httpx.Response:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        return await client.get(path)


def should_describe_each_version_when_routes_are_versioned() -> None:
    app = FastAPI(**DOCS_DISABLED)
    map_minimal_endpoints(app, [ListProducts(), ListProductsV2()], VERSIONING)

    descriptions = describe_api_versions(app, VERSIONING)

    assert [d.group_name for d in descriptions] == ["v1", "v2"]
    assert descriptions[0].is_deprecated
    assert descriptions[0].sunset_policy is not None
    assert not descriptions[1].is_deprecated


def should_fall_back_to_default_version_when_nothing_is_versioned() -> None:
    app = FastAPI(**DOCS_DISABLED)

    descriptions = describe_api_versions(app)

    assert [d.group_name for d in descriptions] == ["v1"]


def should_append_deprecation_and_sunset_when_describing_version() -> None:
    description = describe_api_versions(_versioned_app(), VERSIONING)[0]

    text = build_description(description, "Shop API.")

    assert "has been deprecated" in text
    assert "sunset on 2030-01-01" in text
    assert "Migration guide" in text
    assert text.endswith("<h4>Additional Information</h4>")


def _versioned_app() -> FastAPI:
    app = FastAPI(**DOCS_DISABLED)
    map_minimal_endpoints(app, [ListProducts(), ListProductsV2()], VERSIONING)
    return app


def should_only_include_routes_of_the_version_when_building_document() -> None:
    app = _versioned_app()
    v1, v2 = describe_api_versions(app, VERSIONING)

    doc1 = build_openapi_document(app, v1, OPTIONS)
    doc2 = build_openapi_document(app, v2, OPTIONS)

    assert set(doc1["paths"]) == {"/api/v1/products", "/api/v1/secure"}
    assert set(doc2["paths"]) == {"/api/v2/products"}
    assert doc1["info"]["version"] == "1.0"
    assert doc1["info"]["license"]["name"] == "MIT"
    assert doc1["info"]["contact"] == {"name": "Team"}


def should_mark_operations_deprecated_when_version_is_deprecated() -> None:
    app = _versioned_app()
    v1, v2 = describe_api_versions(app, VERSIONING)

    assert build_openapi_document(app, v1, OPTIONS)["paths"]["/api/v1/products"]["get"][
        "deprecated"
    ]
    assert (
        "deprecated"
        not in build_openapi_document(app, v2, OPTIONS)["paths"]["/api/v2/products"]["get"]
    )


def should_add_security_responses_and_scopes_when_operation_is_protected() -> None:
    app = _versioned_app()
    v1 = describe_api_versions(app, VERSIONING)[0]

    doc = build_openapi_document(app, v1, OPTIONS)
    secure: dict[str, Any] = doc["paths"]["/api/v1/secure"]["get"]
    open_op: dict[str, Any] = doc["paths"]["/api/v1/products"]["get"]

    assert {"401", "403"} <= set(secure["responses"])
    assert secure["security"] == [{"oauth2": ["shop.read"]}]
    assert "401" not in open_op["responses"]
    assert list(doc["components"]["securitySchemes"]) == ["oauth2"]


def should_add_correlation_header_when_enabled() -> None:
    app = _versioned_app()
    v2 = describe_api_versions(app, VERSIONING)[1]

    operation = build_openapi_document(app, v2, OPTIONS)["paths"]["/api/v2/products"]["get"]

    assert any(p["name"] == "correlation-id" for p in operation["parameters"])


def should_build_keycloak_flows_when_mode_is_oauth2() -> None:
    name, scheme = security_scheme(OPTIONS)

    assert name == "oauth2"
    flows = scheme["flows"]
    assert flows["implicit"]["authorizationUrl"] == (
        "http://kc/realms/shop/protocol/openid-connect/auth"
    )
    assert "tokenUrl" not in flows["implicit"]
    assert flows["authorizationCode"]["tokenUrl"].endswith("/protocol/openid-connect/token")
    assert flows["authorizationCode"]["scopes"] == {"shop.read": "Access to shop.read"}


@pytest.mark.parametrize(
    ("mode", "name", "kind"),
    [(SecurityUiMode.API_KEY, "ApiKey", "apiKey"), (SecurityUiMode.JWT, "Bearer", "http")],
)
def should_build_scheme_when_mode_is_api_key_or_jwt(
    mode: SecurityUiMode, name: str, kind: str
) -> None:
    scheme_name, scheme = security_scheme(OpenApiOptions(security_ui_mode=mode))

    assert scheme_name == name
    assert scheme["type"] == kind


async def should_serve_documents_and_uis_when_in_development() -> None:
    app = create_app("Development")

    root = await get(app, "/")
    v1 = await get(app, "/openapi/v1.json")
    swagger = await get(app, "/swagger")
    scalar = await get(app, "/scalar")

    assert root.text == "Shop is started."
    assert v1.json()["info"]["version"] == "1.0"
    assert "SwaggerUIBundle" in swagger.text
    assert "/openapi/v2.json" in swagger.text
    assert scalar.status_code == 200
    assert "Shop" in scalar.text


async def should_hide_docs_when_not_in_development() -> None:
    app = create_app("Production")

    assert (await get(app, "/")).status_code == 200
    for path in ("/openapi/v1.json", "/swagger", "/scalar"):
        assert (await get(app, path)).status_code == 404


def should_reject_app_with_builtin_docs_when_enabling_openapi() -> None:
    app = FastAPI()

    with pytest.raises(ValueError, match="DOCS_DISABLED"):
        use_openapi(app)


async def should_serve_async_api_with_merged_info_when_in_development() -> None:
    app = FastAPI(title="Shop", **DOCS_DISABLED)
    description = describe_api_versions(app)[0]

    mapped = use_async_api(
        app,
        lambda: {"asyncapi": "3.0.0", "info": {"title": "x"}, "channels": {}},
        description=description,
        options=OPTIONS,
        environment="Development",
    )
    response = await get(app, ASYNC_API_JSON_PATH)

    assert mapped
    assert response.json()["info"]["title"] == "Shop"
    assert response.json()["channels"] == {}
    assert (await get(app, "/asyncapi")).status_code == 200


def should_not_map_async_api_when_in_production() -> None:
    app = FastAPI(**DOCS_DISABLED)

    mapped = use_async_api(
        app,
        dict,
        description=describe_api_versions(app)[0],
        environment="Production",
    )

    assert not mapped
