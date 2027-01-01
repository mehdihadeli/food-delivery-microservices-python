from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from enum import Enum

import pytest

from platform_core.domain.enumeration import enum_from_name, enum_from_value
from platform_core.domain.value_objects import (
    Address,
    Amount,
    BirthDate,
    Currency,
    Email,
    MobileNumber,
    Money,
    PhoneNumber,
    PostalCode,
)
from platform_core.exceptions import (
    BadRequestException,
    InvalidAmountException,
    InvalidCurrencyException,
    InvalidDateException,
    InvalidEmailException,
    InvalidPhoneNumberException,
)


class Color(Enum):
    RED = 1
    BLUE = 2


@pytest.mark.parametrize("value", ["0", "-1", "1000000.01"])
def should_reject_amount_when_out_of_range(value: str) -> None:
    with pytest.raises(InvalidAmountException):
        Amount.of(value)


def should_accept_amount_when_at_upper_bound() -> None:
    assert Amount.of("1000000").value == Decimal(1_000_000)


def should_reject_amount_when_not_numeric() -> None:
    with pytest.raises(InvalidAmountException):
        Amount.of("abc")


def should_normalise_currency_when_lowercase() -> None:
    assert Currency("usd").code == "USD"


def should_reject_currency_when_not_iso_4217() -> None:
    with pytest.raises(InvalidCurrencyException):
        Currency("ZZZ")


def should_compare_money_by_value_when_amounts_and_currencies_match() -> None:
    assert Money.of("5", "usd") == Money.of(5, "USD")
    assert hash(Money.of("5", "USD")) == hash(Money.of("5", "USD"))


def should_add_money_when_currencies_match() -> None:
    assert Money.of("5", "USD").plus(Money.of("2.5", "USD")) == Money.of("7.5", "USD")


def should_reject_addition_when_currencies_differ() -> None:
    with pytest.raises(InvalidCurrencyException):
        Money.of("5", "USD").plus(Money.of("5", "EUR"))


def should_normalise_email_when_domain_has_uppercase() -> None:
    assert Email("Alice@Example.COM").value == "Alice@example.com"


@pytest.mark.parametrize("value", ["", "not-an-email", "a@", "@b.com"])
def should_reject_email_when_malformed(value: str) -> None:
    with pytest.raises(InvalidEmailException):
        Email(value)


def should_store_e164_when_phone_number_is_formatted() -> None:
    assert PhoneNumber("+1 (650) 253-0000").value == "+16502530000"


@pytest.mark.parametrize("value", ["", "12345", "+1 123", "abc"])
def should_reject_phone_number_when_invalid(value: str) -> None:
    with pytest.raises(InvalidPhoneNumberException):
        PhoneNumber(value)


def should_accept_mobile_number_when_number_is_mobile() -> None:
    assert MobileNumber("+44 7400 123456").value == "+447400123456"


def should_reject_mobile_number_when_number_is_landline() -> None:
    with pytest.raises(InvalidPhoneNumberException, match="mobile"):
        MobileNumber("+44 20 7946 0958")


def should_compute_completed_years_when_calculating_age() -> None:
    birth = BirthDate(date(2000, 6, 15))

    assert birth.age(today=date(2024, 6, 14)) == 23
    assert birth.age(today=date(2024, 6, 15)) == 24


def should_reject_birth_date_when_in_the_future() -> None:
    with pytest.raises(InvalidDateException):
        BirthDate((datetime.now(UTC) + timedelta(days=2)).date())


def should_reject_birth_date_when_implausibly_old() -> None:
    with pytest.raises(InvalidDateException):
        BirthDate(date(1800, 1, 1))


def should_normalise_postal_code_when_lowercase() -> None:
    assert PostalCode(" sw1a 1aa ").value == "SW1A 1AA"


@pytest.mark.parametrize("value", ["", "1", "!!!!", "12345678901"])
def should_reject_postal_code_when_invalid(value: str) -> None:
    with pytest.raises(BadRequestException):
        PostalCode(value)


def should_reject_address_when_part_is_blank() -> None:
    with pytest.raises(BadRequestException, match="city"):
        Address(country="US", city=" ", detail="1 Main St")


def should_build_address_when_all_parts_are_present() -> None:
    address = Address(
        country="US", city="Austin", detail="1 Main St", postal_code=PostalCode("73301")
    )

    assert address.postal_code == PostalCode("73301")


def should_find_enum_member_when_name_differs_only_by_case() -> None:
    assert enum_from_name(Color, "red") is Color.RED


def should_list_valid_names_when_enum_name_is_unknown() -> None:
    with pytest.raises(BadRequestException, match="RED, BLUE"):
        enum_from_name(Color, "green")


def should_find_enum_member_when_value_is_known() -> None:
    assert enum_from_value(Color, 2) is Color.BLUE


def should_raise_bad_request_when_enum_value_is_unknown() -> None:
    with pytest.raises(BadRequestException):
        enum_from_value(Color, 9)
