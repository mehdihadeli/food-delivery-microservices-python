import httpx
import pytest
from starlette.datastructures import Headers, QueryParams

from platform_core.exceptions import HttpResponseException
from platform_web import (
    ParameterPick,
    all_values,
    ensure_success_status_code_with_detail,
    get_collection,
    get_value,
)


def should_convert_values_and_skip_invalid_when_reading_all_values() -> None:
    query = QueryParams("page=1&page=abc&page=3")

    assert all_values(query, "page", int) == [1, 3]


def should_pick_first_or_last_value_when_getting_a_value() -> None:
    query = QueryParams("n=1&n=2")

    assert get_value(query, "n", int, 0) == 1
    assert get_value(query, "n", int, 0, ParameterPick.LAST) == 2


def should_return_default_when_value_is_missing() -> None:
    assert get_value(QueryParams(""), "n", int, 7) == 7


def should_read_headers_when_source_is_headers() -> None:
    headers = Headers({"x-flag": "true"})

    assert get_value(headers, "x-flag", bool, default=False) is True


def should_parse_json_and_scalars_when_getting_a_collection() -> None:
    query = QueryParams([("ids", "[1, 2]"), ("ids", "3"), ("ids", "x")])

    assert get_collection(query, "ids", int) == [1, 2, 3]


def should_return_default_when_collection_key_is_absent() -> None:
    assert get_collection(QueryParams(""), "ids", int) is None
    assert get_collection(QueryParams(""), "ids", int, [9]) == [9]


def should_raise_with_body_when_downstream_response_is_an_error() -> None:
    response = httpx.Response(409, text="duplicate", headers={"x-id": "1"})

    with pytest.raises(HttpResponseException) as raised:
        ensure_success_status_code_with_detail(response)

    assert raised.value.status_code == 409
    assert raised.value.content == "duplicate"
    assert raised.value.headers["x-id"] == "1"


def should_not_raise_when_downstream_response_is_successful() -> None:
    ensure_success_status_code_with_detail(httpx.Response(204))
