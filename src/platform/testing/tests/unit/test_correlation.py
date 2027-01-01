from uuid import UUID

from platform_testing.correlation import CORRELATION_ID_HEADER, bearer_headers, correlation_headers


def should_generate_correlation_id_when_none_is_given() -> None:
    headers = correlation_headers()

    assert list(headers) == [CORRELATION_ID_HEADER]
    assert UUID(headers[CORRELATION_ID_HEADER])


def should_use_given_correlation_id_when_provided() -> None:
    headers = correlation_headers("trace-123")

    assert headers == {CORRELATION_ID_HEADER: "trace-123"}


def should_add_bearer_and_correlation_headers_when_token_is_given() -> None:
    headers = bearer_headers("token-abc", correlation_id="trace-9")

    assert headers["Authorization"] == "Bearer token-abc"
    assert headers[CORRELATION_ID_HEADER] == "trace-9"
