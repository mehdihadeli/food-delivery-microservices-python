"""URL-segment API versioning with version reporting and sunset headers.

Routes are mounted under a template such as ``/api/{version}/products`` where ``{version}`` becomes
``v1`` / ``v1.1``. A request that also names a version through the ``api-version`` header or query
string must name the same version as the URL, otherwise it is rejected with ``400``.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from email.utils import format_datetime
from logging import getLogger
from typing import Self

from fastapi import Request, Response
from pydantic import AwareDatetime, BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from platform_core.exceptions import BadRequestException

logger = getLogger(__name__)

VERSION_PLACEHOLDER = "{version}"
SUPPORTED_VERSIONS_HEADER = "api-supported-versions"
DEPRECATED_VERSIONS_HEADER = "api-deprecated-versions"
_VERSION_PATTERN = re.compile(r"^[vV]?(?P<major>\d+)(?:\.(?P<minor>\d+))?$")


@dataclass(frozen=True, order=True, slots=True)
class ApiVersion:
    major: int
    minor: int = 0

    @classmethod
    def parse(cls, text: str) -> Self:
        """Parses ``1``, ``1.0``, ``v1`` or ``V1.1``.

        Raises:
            ValueError: When ``text`` is not a version.
        """
        match = _VERSION_PATTERN.match(text.strip())
        if match is None:
            message = f"'{text}' is not a valid API version."
            raise ValueError(message)
        return cls(int(match["major"]), int(match["minor"] or 0))

    @property
    def url_segment(self) -> str:
        return f"v{self.major}" if self.minor == 0 else f"v{self.major}.{self.minor}"

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}"


class SunsetPolicy(BaseModel):
    """Announces that ``version`` retires on ``sunset_date`` (``Sunset`` and ``Link`` headers)."""

    version: str
    sunset_date: AwareDatetime = Field(description="Timezone-aware retirement date.")
    link_url: str | None = None
    link_title: str | None = None
    link_type: str = "text/html"


class VersioningOptions(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VERSIONING_", env_nested_delimiter="__")

    default_version: str = "1.0"
    report_api_versions: bool = True
    header_name: str = "api-version"
    query_name: str = "api-version"
    deprecated_versions: list[str] = Field(default_factory=list)
    sunset_policies: list[SunsetPolicy] = Field(default_factory=list)

    @property
    def default(self) -> ApiVersion:
        return ApiVersion.parse(self.default_version)


def versioned_prefix(template: str, version: ApiVersion) -> str:
    """Replaces ``{version}`` in ``template`` with the version's URL segment."""
    return template.replace(VERSION_PLACEHOLDER, version.url_segment)


def _explicit_versions(request: Request, options: VersioningOptions) -> list[ApiVersion]:
    raw_values = [
        *request.headers.getlist(options.header_name),
        *request.query_params.getlist(options.query_name),
    ]
    try:
        return [ApiVersion.parse(value) for value in raw_values]
    except ValueError as error:
        message = "The requested API version is invalid."
        raise BadRequestException(message, errors=[str(error)]) from error


def get_requested_api_version(request: Request, options: VersioningOptions) -> ApiVersion:
    """The version named by the URL segment, header or query string; the default otherwise."""
    state_version = getattr(request.state, "api_version", None)
    if isinstance(state_version, ApiVersion):
        return state_version
    explicit = _explicit_versions(request, options)
    return explicit[0] if explicit else options.default


class ApiVersionDependency:
    """Router dependency: validates the explicit version and adds the reporting headers.

    The OpenAPI package reads ``version`` and ``supported`` to build one document per version.
    """

    def __init__(
        self, *, version: ApiVersion, supported: Iterable[ApiVersion], options: VersioningOptions
    ) -> None:
        self.version = version
        self.supported = tuple(sorted(set(supported)))
        self._options = options
        self._supported_text = ", ".join(str(item) for item in self.supported)
        deprecated = sorted({ApiVersion.parse(item) for item in options.deprecated_versions})
        self._deprecated_text = ", ".join(str(item) for item in deprecated)
        self._policy = next(
            (item for item in options.sunset_policies if ApiVersion.parse(item.version) == version),
            None,
        )

    async def __call__(self, request: Request, response: Response) -> ApiVersion:
        for explicit in _explicit_versions(request, self._options):
            if explicit != self.version:
                message = (
                    f"The requested API version '{explicit}' does not match the "
                    f"resource version '{self.version}'."
                )
                raise BadRequestException(message, errors=[message])
        request.state.api_version = self.version

        if self._options.report_api_versions:
            response.headers[SUPPORTED_VERSIONS_HEADER] = self._supported_text
            if self._deprecated_text:
                response.headers[DEPRECATED_VERSIONS_HEADER] = self._deprecated_text
        if self._policy is not None:
            _apply_sunset(response, self._policy)
        return self.version


def create_version_dependency(
    *, version: ApiVersion, supported: Iterable[ApiVersion], options: VersioningOptions
) -> ApiVersionDependency:
    return ApiVersionDependency(version=version, supported=supported, options=options)


def _apply_sunset(response: Response, policy: SunsetPolicy) -> None:
    response.headers["Sunset"] = format_datetime(policy.sunset_date, usegmt=True)
    if policy.link_url:
        link = f'<{policy.link_url}>; rel="sunset"; type="{policy.link_type}"'
        if policy.link_title:
            link += f'; title="{policy.link_title}"'
        response.headers["Link"] = link
