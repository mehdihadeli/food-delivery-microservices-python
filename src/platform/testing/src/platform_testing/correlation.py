"""Request headers for tests: correlation ids and bearer tokens."""

from uuid import UUID, uuid4

CORRELATION_ID_HEADER = "X-Correlation-ID"
"""Header read by the correlation middleware; HTTP header names are case-insensitive."""


def correlation_headers(correlation_id: str | UUID | None = None) -> dict[str, str]:
    """Returns a correlation header, generating a fresh id when none is given."""
    value = str(correlation_id) if correlation_id is not None else str(uuid4())
    return {CORRELATION_ID_HEADER: value}


def bearer_headers(token: str, *, correlation_id: str | UUID | None = None) -> dict[str, str]:
    """Returns an `Authorization` bearer header plus a correlation header."""
    return {
        "Authorization": f"Bearer {token}",
        **correlation_headers(correlation_id),
    }
