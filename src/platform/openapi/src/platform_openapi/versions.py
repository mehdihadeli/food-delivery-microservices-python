"""Discovers the API versions mounted on an application and describes them."""

from dataclasses import dataclass
from datetime import UTC
from html import escape

from fastapi import FastAPI
from fastapi.routing import RouteContext, iter_route_contexts

from platform_web.versioning import (
    ApiVersion,
    ApiVersionDependency,
    SunsetPolicy,
    VersioningOptions,
)


@dataclass(frozen=True, slots=True)
class ApiVersionDescription:
    """One documented API version (``ApiVersionDescription`` in Asp.Versioning)."""

    api_version: ApiVersion
    group_name: str
    is_deprecated: bool = False
    sunset_policy: SunsetPolicy | None = None


def route_version(route: RouteContext) -> ApiVersion | None:
    """The version a route was mounted for, or ``None`` for unversioned routes."""
    for dependency in getattr(route, "dependencies", []):
        if isinstance(dependency.dependency, ApiVersionDependency):
            return dependency.dependency.version
    return None


def describe_api_versions(
    app: FastAPI, versioning: VersioningOptions | None = None
) -> list[ApiVersionDescription]:
    """Every version found on the application's routes, oldest first.

    Falls back to the default version (covering all routes) when nothing is versioned.
    """
    versioning = versioning or VersioningOptions()
    deprecated = {ApiVersion.parse(item) for item in versioning.deprecated_versions}
    policies = {ApiVersion.parse(item.version): item for item in versioning.sunset_policies}
    versions = sorted(
        {v for route in iter_route_contexts(app.routes) if (v := route_version(route)) is not None}
    )
    if not versions:
        versions = [versioning.default]
    return [
        ApiVersionDescription(
            api_version=version,
            group_name=version.url_segment,
            is_deprecated=version in deprecated,
            sunset_policy=policies.get(version),
        )
        for version in versions
    ]


def build_description(description: ApiVersionDescription, text: str | None) -> str:
    """Appends deprecation and sunset information to the API description."""
    parts = [text or ""]
    if description.is_deprecated:
        parts.append(" This API version has been deprecated.")
    policy = description.sunset_policy
    if policy is not None:
        sunset = policy.sunset_date.astimezone(UTC).date().isoformat()
        parts.append(f" The API will be sunset on {sunset}.")
        if policy.link_url and policy.link_type == "text/html":
            title = escape(policy.link_title or policy.link_url)
            parts.append(
                f'\n<h4>Links</h4><ul><li><a href="{escape(policy.link_url)}">{title}</a></li></ul>'
            )
    parts.append("<h4>Additional Information</h4>")
    return "".join(parts)
