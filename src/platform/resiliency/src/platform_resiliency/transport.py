"""httpx transport and client factory that apply the resilience pipeline to every request."""

from collections.abc import Callable
from logging import getLogger

import httpx

from platform_core.messages import current_correlation_id
from platform_resiliency.options import HttpClientOptions, PolicyOptions
from platform_resiliency.pipeline import ResiliencePipeline

logger = getLogger(__name__)

CORRELATION_ID_HEADER = "X-Correlation-Id"
_RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})


class _RetryableResponseError(httpx.HTTPStatusError):
    """Carries a retryable response so the last one can be returned once retries are spent."""


class ResilientTransport(httpx.AsyncBaseTransport):
    """Wraps another transport with retry, circuit breaker, bulkhead and timeout.

    Responses with a retryable status (408, 429 and 5xx) are retried and count towards the
    circuit breaker; once attempts are exhausted the last response is returned to the caller
    unchanged, as ``HttpClient`` does in .NET. The circuit is named after the target host.
    Requests are replayed, so bodies must be re-readable (bytes, JSON, forms), not one-shot streams.
    """

    def __init__(
        self,
        inner: httpx.AsyncBaseTransport,
        pipeline: ResiliencePipeline,
        *,
        retryable_status_codes: frozenset[int] = _RETRYABLE_STATUS_CODES,
    ) -> None:
        self._inner = inner
        self._pipeline = pipeline
        self._retryable = retryable_status_codes

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        async def attempt() -> httpx.Response:
            response = await self._inner.handle_async_request(request)
            if response.status_code not in self._retryable:
                return response
            # Read before closing so the response stays usable if it is the one returned.
            await response.aread()
            await response.aclose()
            message = f"Retryable status {response.status_code}"
            raise _RetryableResponseError(message, request=request, response=response)

        try:
            return await self._pipeline.execute(attempt, circuit=request.url.host)
        except _RetryableResponseError as exc:
            logger.warning(
                "Giving up on %s %s with status %d",
                request.method,
                request.url.host,
                exc.response.status_code,
            )
            return exc.response

    async def aclose(self) -> None:
        await self._inner.aclose()


def create_http_client(  # noqa: PLR0913
    options: HttpClientOptions,
    *,
    policy: PolicyOptions | None = None,
    pipeline: ResiliencePipeline | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    headers: dict[str, str] | None = None,
    correlation_id_provider: Callable[[], str | None] | None = None,
) -> httpx.AsyncClient:
    """Builds an ``httpx.AsyncClient`` bound to ``options.base_address`` with resilience applied.

    The correlation id of the current context (when set) is propagated in ``X-Correlation-Id``,
    which is the header propagation done by the .NET client factory.
    """
    policy = policy or PolicyOptions()
    pipeline = pipeline or ResiliencePipeline(policy)
    inner = transport or httpx.AsyncHTTPTransport()
    provider = correlation_id_provider or _context_correlation_id

    async def propagate_correlation(request: httpx.Request) -> None:
        correlation_id = provider()
        if correlation_id is not None and CORRELATION_ID_HEADER not in request.headers:
            request.headers[CORRELATION_ID_HEADER] = correlation_id

    timeout = policy.timeout.timeout_in_seconds
    return httpx.AsyncClient(
        base_url=options.base_address,
        transport=ResilientTransport(inner, pipeline),
        # The pipeline enforces the total timeout; httpx's own default (5 s) must not undercut it.
        timeout=httpx.Timeout(timeout),
        headers=headers,
        event_hooks={"request": [propagate_correlation]},
    )


def _context_correlation_id() -> str | None:
    correlation_id = current_correlation_id()
    return None if correlation_id is None else str(correlation_id)
