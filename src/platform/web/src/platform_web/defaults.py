"""One call that applies the standard web pipeline."""

from collections.abc import Sequence

from fastapi import FastAPI

from platform_web.compression import CompressionOptions, add_compression
from platform_web.cors import CorsOptions, add_default_cors
from platform_web.environments import current_environment
from platform_web.problem_details import (
    ProblemDetailMapper,
    ProblemDetailsFactory,
    add_problem_details,
)
from platform_web.rate_limit import RateLimitOptions, add_rate_limiting


def configure_web_defaults(  # noqa: PLR0913
    app: FastAPI,
    *,
    environment: str | None = None,
    problem_mappers: Sequence[ProblemDetailMapper] = (),
    cors: CorsOptions | None = None,
    compression: CompressionOptions | None = None,
    rate_limit: RateLimitOptions | None = None,
) -> ProblemDetailsFactory:
    """Adds problem details, rate limiting, compression and CORS.

    Middleware added later wraps the earlier ones, so the order is: problem details closest to the
    routes, then rate limiting, compression and finally CORS outermost (so even error and 429
    responses carry CORS headers).
    """
    environment = environment or current_environment()
    factory = add_problem_details(app, mappers=problem_mappers, environment=environment)
    add_rate_limiting(app, rate_limit)
    add_compression(app, compression)
    add_default_cors(app, environment=environment, options=cors)
    return factory
