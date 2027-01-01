"""Metric views."""

from collections.abc import Sequence

from opentelemetry.sdk.metrics.view import ExplicitBucketHistogramAggregation, View

# Same boundaries (seconds) the .NET building block applies to http.server.request.duration.
HTTP_DURATION_BOUNDARIES_SECONDS: tuple[float, ...] = (
    0,
    0.005,
    0.01,
    0.025,
    0.05,
    0.075,
    0.1,
    0.25,
    0.5,
    0.75,
    1,
    2.5,
    5,
    7.5,
    10,
)


def http_server_duration_views() -> Sequence[View]:
    """Histogram buckets for server request duration.

    The stable semantic convention reports seconds; the legacy one (the default of the Python
    instrumentations) reports milliseconds, so both instruments get matching boundaries.
    """
    milliseconds = tuple(boundary * 1000 for boundary in HTTP_DURATION_BOUNDARIES_SECONDS)
    return [
        View(
            instrument_name="http.server.request.duration",
            aggregation=ExplicitBucketHistogramAggregation(HTTP_DURATION_BOUNDARIES_SECONDS),
        ),
        View(
            instrument_name="http.server.duration",
            aggregation=ExplicitBucketHistogramAggregation(milliseconds),
        ),
    ]
