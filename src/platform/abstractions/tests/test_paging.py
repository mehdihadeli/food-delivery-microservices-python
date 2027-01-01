import pytest

from platform_abstractions.paging import MAX_PAGE_SIZE, PageList, PageRequest


def should_compute_offset_when_page_is_beyond_first() -> None:
    request = PageRequest(page=3, page_size=10)

    assert request.offset == 20


@pytest.mark.parametrize(
    ("page", "page_size"),
    [(0, 10), (-1, 10), (1, 0), (1, MAX_PAGE_SIZE + 1)],
)
def should_reject_page_request_when_values_are_out_of_range(page: int, page_size: int) -> None:
    with pytest.raises(ValueError, match="page"):
        PageRequest(page=page, page_size=page_size)


def should_report_total_pages_and_neighbours_when_results_span_pages() -> None:
    page = PageList(items=(1, 2), total_items=5, page=2, page_size=2)

    assert page.total_pages == 3
    assert page.has_previous is True
    assert page.has_next is True


def should_have_no_pages_when_there_are_no_items() -> None:
    page: PageList[int] = PageList()

    assert page.total_pages == 0
    assert page.has_previous is False
    assert page.has_next is False


def should_map_items_when_projecting_a_page() -> None:
    page = PageList(items=(1, 2), total_items=2, page=1, page_size=10)

    mapped = page.map(str)

    assert mapped.items == ("1", "2")
    assert mapped.total_items == 2
