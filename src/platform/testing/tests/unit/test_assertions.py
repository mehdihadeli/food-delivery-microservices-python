from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import BaseModel

from platform_testing import (
    IsNow,
    IsStr,
    IsUUID,
    assert_equivalent,
    assert_response,
    equivalence_differences,
)


@dataclass
class Order:
    id: UUID
    name: str
    total: float
    created: datetime
    tags: list[str]


class OrderDto(BaseModel):
    name: str
    total: float


def make_order(**changes: object) -> Order:
    values: dict[str, object] = {
        "id": uuid4(),
        "name": "pizza",
        "total": 10.5,
        "created": datetime.now(UTC),
        "tags": ["a", "b"],
    }
    values.update(changes)
    return Order(**values)


def should_be_equivalent_when_dataclass_matches_mapping() -> None:
    order = make_order()

    assert_equivalent(
        order,
        {
            "id": order.id,
            "name": "pizza",
            "total": 10.5,
            "created": order.created,
            "tags": ["a", "b"],
        },
    )


def should_be_equivalent_when_different_types_hold_the_same_members() -> None:
    assert_equivalent(OrderDto(name="x", total=1.0), {"name": "x", "total": 1.0})


def should_skip_members_when_they_are_ignored() -> None:
    assert_equivalent(make_order(), make_order(), ignore={"id", "created"})


def should_list_every_difference_when_values_are_not_equivalent() -> None:
    differences = equivalence_differences(
        {"a": 1, "b": [1, 2], "c": "x"}, {"a": 2, "b": [1, 3], "d": "y"}
    )

    assert sorted(differences) == [
        "$.a: 1 != 2",
        "$.b[1]: 2 != 3",
        "$.c: unexpected (got 'x')",
        "$.d: missing (expected 'y')",
    ]


def should_raise_with_all_differences_when_assertion_fails() -> None:
    with pytest.raises(AssertionError, match=r"\$\.a: 1 != 2"):
        assert_equivalent({"a": 1}, {"a": 2})


def should_accept_datetimes_when_within_tolerance() -> None:
    now = datetime.now(UTC)

    assert_equivalent({"at": now}, {"at": now + timedelta(milliseconds=500)})


def should_reject_datetimes_when_beyond_tolerance() -> None:
    now = datetime.now(UTC)

    differences = equivalence_differences({"at": now}, {"at": now + timedelta(seconds=5)})

    assert len(differences) == 1


def should_reject_datetimes_when_timezone_awareness_differs() -> None:
    differences = equivalence_differences(datetime.now(UTC), datetime.now())  # noqa: DTZ005

    assert "timezone awareness" in differences[0]


def should_compare_floats_when_they_are_nearly_equal() -> None:
    assert_equivalent({"v": 0.1 + 0.2}, {"v": 0.3})


def should_ignore_order_when_requested() -> None:
    assert_equivalent([1, 2, 3], [3, 1, 2], ignore_order=True)
    assert equivalence_differences([1, 2, 3], [3, 1, 2])


def should_report_unmatched_element_when_ignoring_order() -> None:
    differences = equivalence_differences([1, 2], [1, 9], ignore_order=True)

    assert differences == ["$[1]: no element equivalent to 9"]


def should_report_length_when_sequences_differ_in_size() -> None:
    assert equivalence_differences([1], [1, 2]) == ["$: length 1 != 2"]


def should_accept_dirty_equals_matchers_when_expecting_flexible_values() -> None:
    order = make_order()

    assert_equivalent(
        order,
        {
            "id": IsUUID(),
            "name": IsStr(),
            "total": 10.5,
            "created": IsNow(tz=UTC),
            "tags": ["a", "b"],
        },
    )


def build_response(status: int = 200, json: object = None) -> httpx.Response:
    return httpx.Response(status, json=json, request=httpx.Request("GET", "http://test/orders"))


def should_pass_fluent_checks_when_response_matches() -> None:
    response = build_response(201, {"name": "pizza", "total": 3.0})

    assert_response(response).has_status(201).is_success().has_content_type(
        "application/json"
    ).has_json({"name": "pizza", "total": 3.0}).has_header("content-type")


def should_include_request_and_body_when_status_does_not_match() -> None:
    response = build_response(400, {"detail": "nope"})

    with pytest.raises(
        AssertionError, match=r"GET http://test/orders: expected status 200"
    ) as raised:
        assert_response(response).has_status(200)

    assert "nope" in str(raised.value)


def should_check_status_class_when_using_class_assertions() -> None:
    assert_response(build_response(404, {})).is_client_error()
    assert_response(build_response(503, {})).is_server_error()
    with pytest.raises(AssertionError):
        assert_response(build_response(200, {})).is_client_error()


def should_check_problem_details_when_response_is_a_problem() -> None:
    response = build_response(404, {"status": 404, "title": "Not Found", "detail": "gone"})

    assert_response(response).has_problem_details(404, title="Not Found", detail="gone")


def should_fail_problem_details_when_title_differs() -> None:
    response = build_response(404, {"status": 404, "title": "Other"})

    with pytest.raises(AssertionError, match="expected title"):
        assert_response(response).has_problem_details(404, title="Not Found")


def should_parse_body_when_converting_to_a_model() -> None:
    dto = assert_response(build_response(200, {"name": "x", "total": 2.0})).json_as(OrderDto)

    assert dto == OrderDto(name="x", total=2.0)


def should_fail_header_check_when_header_is_missing() -> None:
    with pytest.raises(AssertionError, match="x-missing"):
        assert_response(build_response(200, {})).has_header("x-missing")
