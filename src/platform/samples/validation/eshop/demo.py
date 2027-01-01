"""Runs valid and invalid order requests through PlaceOrderValidator."""

from logging import getLogger
from uuid import uuid4

from eshop.requests import PlaceOrderRequest
from eshop.validators import PlaceOrderValidator
from platform_validation import RequestValidationException, ensure_valid

logger = getLogger(__name__)


def sample_requests() -> list[PlaceOrderRequest]:
    restaurant_id = uuid4()
    valid = PlaceOrderRequest(
        customer_name="Ada Lovelace",
        customer_email="ada@example.com",
        restaurant_id=restaurant_id,
        item_name="Margherita pizza",
        quantity=2,
        delivery_note="Ring the bell",
    )
    invalid = PlaceOrderRequest(
        customer_name="",
        customer_email="not-an-email",
        restaurant_id=restaurant_id,
        item_name="Sushi platter",
        quantity=50,
    )
    return [valid, invalid]


async def run_demo() -> None:
    validator = PlaceOrderValidator()
    for request in sample_requests():
        try:
            await ensure_valid(request, [validator])
        except RequestValidationException as error:
            logger.info("Order rejected: %d failure(s)", len(error.failures))
            print(f"REJECTED {request.item_name!r}:")  # noqa: T201
            for failure in error.failures:
                print(f"  - {failure}")  # noqa: T201
        else:
            print(f"ACCEPTED {request.item_name!r} x{request.quantity}")  # noqa: T201
