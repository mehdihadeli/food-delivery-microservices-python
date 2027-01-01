"""RFC 9457 problem details: one global handler turns any exception into a problem response.

Equivalent of the .NET ``DefaultExceptionHandler`` and ``IProblemDetailMapper``: every exception
raised anywhere in the application is mapped to an HTTP status and written as
``application/problem+json`` with ``title`` (exception type), ``detail`` (message), ``instance``
(``METHOD path``), ``traceId`` and, in development only, ``stackTrace``.
"""

import socket
import traceback
import uuid
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from http import HTTPStatus
from logging import getLogger
from typing import Any, Protocol

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from opentelemetry import trace
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from platform_core.exceptions import CustomException
from platform_web.environments import is_development

logger = getLogger(__name__)

PROBLEM_MEDIA_TYPE = "application/problem+json"
GENERIC_SERVER_ERROR_DETAIL = "An unexpected error occurred."

_RFC9110 = "https://www.rfc-editor.org/rfc/rfc9110.html"
_PROBLEM_TYPES: dict[int, str] = {
    400: f"{_RFC9110}#section-15.5.1",
    401: f"{_RFC9110}#section-15.5.2",
    403: f"{_RFC9110}#section-15.5.4",
    404: f"{_RFC9110}#section-15.5.5",
    409: f"{_RFC9110}#section-15.5.10",
    422: f"{_RFC9110}#section-15.5.21",
    429: "https://www.rfc-editor.org/rfc/rfc6585.html#section-4",
    500: f"{_RFC9110}#section-15.6.1",
    502: f"{_RFC9110}#section-15.6.3",
    503: f"{_RFC9110}#section-15.6.4",
    504: f"{_RFC9110}#section-15.6.5",
}


class ProblemDetails(BaseModel):
    """Problem details body; ``trace_id``, ``errors`` and ``stack_trace`` are the extensions."""

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    type: str | None = None
    title: str | None = None
    status: int | None = None
    detail: str | None = None
    instance: str | None = None
    trace_id: str | None = Field(default=None, alias="traceId")
    errors: list[str] | None = None
    stack_trace: str | None = Field(default=None, alias="stackTrace")


class ProblemDetailMapper(Protocol):
    """Maps an exception to an HTTP status; returns ``None`` when it does not know the exception."""

    def get_mapped_status_code(self, exception: BaseException) -> int | None: ...


class DefaultProblemDetailMapper:
    def get_mapped_status_code(self, exception: BaseException) -> int | None:  # noqa: PLR0911
        if isinstance(exception, CustomException):
            return exception.status_code
        if isinstance(exception, StarletteHTTPException):
            return exception.status_code
        if isinstance(exception, RequestValidationError):
            return HTTPStatus.BAD_REQUEST
        if isinstance(exception, httpx.HTTPStatusError):
            return exception.response.status_code
        if isinstance(exception, httpx.TimeoutException):
            return HTTPStatus.GATEWAY_TIMEOUT
        if isinstance(exception, httpx.RequestError):
            return HTTPStatus.BAD_GATEWAY
        if isinstance(exception, ValueError):
            return HTTPStatus.BAD_REQUEST
        return None


def problem_type_for(status_code: int) -> str | None:
    return _PROBLEM_TYPES.get(status_code)


def current_trace_id() -> str:
    """The active OpenTelemetry trace id, or a fresh identifier when there is no active trace."""
    context = trace.get_current_span().get_span_context()
    if context.is_valid:
        return format(context.trace_id, "032x")
    return uuid.uuid4().hex


def problem_response(  # noqa: PLR0913
    status_code: int,
    *,
    title: str | None = None,
    detail: str | None = None,
    instance: str | None = None,
    type_: str | None = None,
    extensions: Mapping[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Builds an ``application/problem+json`` response (``TypedResults.Problem`` equivalent)."""
    problem = ProblemDetails(
        type=type_ or problem_type_for(status_code),
        title=title or HTTPStatus(status_code).phrase,
        status=status_code,
        detail=detail,
        instance=instance,
        **(extensions or {}),
    )
    return JSONResponse(
        problem.model_dump(by_alias=True, exclude_none=True),
        status_code=status_code,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=dict(headers) if headers else None,
    )


def not_found_problem(detail: str | None = None, **options: Any) -> JSONResponse:  # noqa: ANN401
    return problem_response(HTTPStatus.NOT_FOUND, detail=detail, **options)


def conflict_problem(detail: str | None = None, **options: Any) -> JSONResponse:  # noqa: ANN401
    return problem_response(HTTPStatus.CONFLICT, detail=detail, **options)


def unauthorized_problem(detail: str | None = None, **options: Any) -> JSONResponse:  # noqa: ANN401
    return problem_response(HTTPStatus.UNAUTHORIZED, detail=detail, **options)


def forbidden_problem(detail: str | None = None, **options: Any) -> JSONResponse:  # noqa: ANN401
    return problem_response(HTTPStatus.FORBIDDEN, detail=detail, **options)


def internal_problem(detail: str | None = None, **options: Any) -> JSONResponse:  # noqa: ANN401
    return problem_response(HTTPStatus.INTERNAL_SERVER_ERROR, detail=detail, **options)


def problem_responses(
    descriptions: Mapping[int, str],
) -> dict[int | str, dict[str, Any]]:
    """OpenAPI ``responses=`` entries documenting problem responses, e.g. ``{404: "Not found"}``."""
    return {
        status_code: {
            "model": ProblemDetails,
            "description": description,
            "content": {
                PROBLEM_MEDIA_TYPE: {"schema": {"$ref": "#/components/schemas/ProblemDetails"}}
            },
        }
        for status_code, description in descriptions.items()
    }


class ProblemDetailsFactory:
    """Turns exceptions into problem responses and logs them."""

    def __init__(
        self,
        *,
        mappers: Iterable[ProblemDetailMapper] = (),
        include_stack_trace: bool = False,
        machine_name: str | None = None,
    ) -> None:
        self._mappers: tuple[ProblemDetailMapper, ...] = (*mappers, DefaultProblemDetailMapper())
        self._include_stack_trace = include_stack_trace
        self._machine_name = machine_name or socket.gethostname()

    def status_code_for(self, exception: BaseException) -> int:
        """The first mapper that recognises the exception wins; unknown exceptions are 500."""
        for mapper in self._mappers:
            mapped = mapper.get_mapped_status_code(exception)
            if mapped is not None:
                return int(mapped)
        return HTTPStatus.INTERNAL_SERVER_ERROR

    def create_response(self, request: Request, exception: BaseException) -> JSONResponse:
        status_code = self.status_code_for(exception)
        trace_id = current_trace_id()
        self._log(exception, status_code, trace_id)

        # Messages of unexpected server errors may contain internals; only show them in development.
        expose = (
            isinstance(exception, CustomException)
            or status_code < HTTPStatus.INTERNAL_SERVER_ERROR
            or self._include_stack_trace
        )
        extensions: dict[str, Any] = {"traceId": trace_id}
        errors = _errors_of(exception)
        if errors:
            extensions["errors"] = errors
        if self._include_stack_trace:
            extensions["stackTrace"] = "".join(traceback.format_exception(exception))
        return problem_response(
            status_code,
            title=_title_of(exception, status_code, expose=expose),
            detail=_detail_of(exception, expose=expose),
            instance=f"{request.method} {request.url.path}",
            extensions=extensions,
            headers=_headers_of(exception),
        )

    async def handle(self, request: Request, exception: Exception) -> Response:
        """Signature accepted by ``FastAPI.add_exception_handler``."""
        return self.create_response(request, exception)

    def _log(self, exception: BaseException, status_code: int, trace_id: str) -> None:
        if status_code >= HTTPStatus.INTERNAL_SERVER_ERROR:
            logger.error(
                "Could not process a request on machine %s. TraceId: %s",
                self._machine_name,
                trace_id,
                exc_info=exception,
            )
        else:
            logger.warning(
                "Request failed with %s on machine %s. TraceId: %s: %s",
                status_code,
                self._machine_name,
                trace_id,
                exception,
            )


def _errors_of(exception: BaseException) -> list[str]:
    if isinstance(exception, CustomException):
        return list(exception.errors)
    if isinstance(exception, RequestValidationError):
        return [
            f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
            for error in exception.errors()
        ]
    return []


def _title_of(exception: BaseException, status_code: int, *, expose: bool) -> str:
    framework = isinstance(exception, StarletteHTTPException | RequestValidationError)
    if expose and not framework:
        return type(exception).__name__
    return HTTPStatus(status_code).phrase if status_code in HTTPStatus else "Error"


def _detail_of(exception: BaseException, *, expose: bool) -> str:
    if isinstance(exception, RequestValidationError):
        return "One or more validation errors occurred."
    if isinstance(exception, StarletteHTTPException):
        return str(exception.detail)
    if not expose:
        return GENERIC_SERVER_ERROR_DETAIL
    return str(exception)


def _headers_of(exception: BaseException) -> dict[str, str] | None:
    if isinstance(exception, StarletteHTTPException) and exception.headers:
        return dict(exception.headers)
    return None


class ProblemDetailsMiddleware:
    """Catches exceptions that escape the routes and answers with a problem response.

    Unlike an ``Exception`` handler this does not re-raise after responding, and when it is added
    before the CORS middleware the error response still carries the CORS headers.
    """

    def __init__(self, app: ASGIApp, *, factory: ProblemDetailsFactory) -> None:
        self.app = app
        self._factory = factory

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exception:
            if response_started:
                raise
            response = self._factory.create_response(Request(scope, receive), exception)
            await response(scope, receive, send)


def add_problem_details(
    app: FastAPI,
    *,
    mappers: Sequence[ProblemDetailMapper] = (),
    environment: str | None = None,
) -> ProblemDetailsFactory:
    """Installs the global exception handling on ``app`` and returns the factory.

    Call it before adding other middleware so the handler sits closest to the routes.
    """
    factory = ProblemDetailsFactory(
        mappers=mappers, include_stack_trace=is_development(environment)
    )
    handler: Callable[[Request, Exception], Awaitable[Response]] = factory.handle
    for exception_type in (StarletteHTTPException, RequestValidationError, CustomException):
        app.add_exception_handler(exception_type, handler)
    app.add_middleware(ProblemDetailsMiddleware, factory=factory)
    return factory
