"""Helpers for downstream HTTP calls."""

import httpx

from platform_core.exceptions import HttpResponseException


def ensure_success_status_code_with_detail(response: httpx.Response) -> None:
    """Like ``raise_for_status`` but raises ``HttpResponseException`` carrying the body.

    Raises:
        HttpResponseException: For any status code of 400 and above.
    """
    if response.status_code < httpx.codes.BAD_REQUEST:
        return
    raise HttpResponseException(
        response.text, status_code=response.status_code, headers=dict(response.headers)
    )
