"""Value objects: immutable, validated on construction and equal by value."""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Self

import phonenumbers
import pycountry
from pydantic import EmailStr, TypeAdapter, ValidationError

from platform_core.exceptions import (
    BadRequestException,
    InvalidAmountException,
    InvalidCurrencyException,
    InvalidDateException,
    InvalidEmailException,
    InvalidPhoneNumberException,
)

MAX_AMOUNT = Decimal(1_000_000)
MAX_AGE_YEARS = 150
_EMAIL_ADAPTER: TypeAdapter[str] = TypeAdapter(EmailStr)
_POSTAL_CODE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 -]{1,8}[A-Za-z0-9]$")


@dataclass(frozen=True, slots=True)
class ValueObject:
    """Base class: equality and hashing come from the dataclass fields of the subclass."""


@dataclass(frozen=True, slots=True)
class Amount(ValueObject):
    """A positive quantity up to `MAX_AMOUNT`."""

    value: Decimal

    def __post_init__(self) -> None:
        if self.value <= 0 or self.value > MAX_AMOUNT:
            message = f"Amount must be greater than 0 and at most {MAX_AMOUNT}."
            raise InvalidAmountException(message)

    @classmethod
    def of(cls, value: Decimal | int | str) -> Self:
        """Builds an amount from a number or numeric string (floats are rejected as inexact)."""
        try:
            return cls(Decimal(value))
        except InvalidOperation:
            message = f"'{value}' is not a valid amount."
            raise InvalidAmountException(message) from None


@dataclass(frozen=True, slots=True)
class Currency(ValueObject):
    """An ISO 4217 currency code, normalised to upper case."""

    code: str

    def __post_init__(self) -> None:
        normalised = self.code.strip().upper()
        if pycountry.currencies.get(alpha_3=normalised) is None:
            message = f"'{self.code}' is not a valid ISO 4217 currency code."
            raise InvalidCurrencyException(message)
        object.__setattr__(self, "code", normalised)

    def __str__(self) -> str:
        return self.code


@dataclass(frozen=True, slots=True)
class Money(ValueObject):
    """An amount of a specific currency."""

    amount: Amount
    currency: Currency

    @classmethod
    def of(cls, value: Decimal | int | str, currency: str) -> Self:
        return cls(Amount.of(value), Currency(currency))

    def plus(self, other: Self) -> Self:
        self._ensure_same_currency(other)
        return type(self)(Amount(self.amount.value + other.amount.value), self.currency)

    def _ensure_same_currency(self, other: Self) -> None:
        if self.currency != other.currency:
            message = f"Cannot combine {self.currency} with {other.currency}."
            raise InvalidCurrencyException(message)


@dataclass(frozen=True, slots=True)
class Email(ValueObject):
    """A syntactically valid email address (no deliverability lookup)."""

    value: str

    def __post_init__(self) -> None:
        try:
            normalised = _EMAIL_ADAPTER.validate_python(self.value.strip())
        except ValidationError:
            message = f"'{self.value}' is not a valid email address."
            raise InvalidEmailException(message) from None
        object.__setattr__(self, "value", normalised)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class PhoneNumber(ValueObject):
    """A valid international phone number stored in E.164 form (for example `+14155552671`)."""

    value: str

    def __post_init__(self) -> None:
        parsed = self._parse(self.value)
        object.__setattr__(
            self, "value", phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        )

    @staticmethod
    def _parse(raw: str) -> phonenumbers.PhoneNumber:
        try:
            parsed = phonenumbers.parse(raw.strip(), None)
        except phonenumbers.NumberParseException:
            message = f"'{raw}' is not a valid phone number; use the international +<code> form."
            raise InvalidPhoneNumberException(message) from None
        if not phonenumbers.is_valid_number(parsed):
            message = f"'{raw}' is not a valid phone number."
            raise InvalidPhoneNumberException(message)
        return parsed

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class MobileNumber(PhoneNumber):
    """A phone number that can receive SMS (mobile or fixed-line-or-mobile)."""

    def __post_init__(self) -> None:
        PhoneNumber.__post_init__(self)
        number_type = phonenumbers.number_type(phonenumbers.parse(self.value, None))
        mobile_types = {
            phonenumbers.PhoneNumberType.MOBILE,
            phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE,
        }
        if number_type not in mobile_types:
            message = f"'{self.value}' is not a mobile number."
            raise InvalidPhoneNumberException(message)


@dataclass(frozen=True, slots=True)
class BirthDate(ValueObject):
    """A date of birth that is not in the future and not older than `MAX_AGE_YEARS`."""

    value: date

    def __post_init__(self) -> None:
        today = datetime.now(UTC).date()
        if self.value > today:
            message = "Birth date cannot be in the future."
            raise InvalidDateException(message)
        if self.age(today=today) > MAX_AGE_YEARS:
            message = f"Birth date cannot be more than {MAX_AGE_YEARS} years ago."
            raise InvalidDateException(message)

    def age(self, *, today: date | None = None) -> int:
        """Completed years on `today` (default: the current UTC date)."""
        reference = today or datetime.now(UTC).date()
        had_birthday = (reference.month, reference.day) >= (self.value.month, self.value.day)
        return reference.year - self.value.year - (0 if had_birthday else 1)


@dataclass(frozen=True, slots=True)
class PostalCode(ValueObject):
    """A postal code of 3 to 10 letters, digits, spaces or hyphens."""

    value: str

    def __post_init__(self) -> None:
        normalised = self.value.strip().upper()
        if not _POSTAL_CODE.fullmatch(normalised):
            message = f"'{self.value}' is not a valid postal code."
            raise BadRequestException(message)
        object.__setattr__(self, "value", normalised)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class Address(ValueObject):
    """A postal address."""

    country: str
    city: str
    detail: str
    postal_code: PostalCode | None = None

    def __post_init__(self) -> None:
        for name in ("country", "city", "detail"):
            if not getattr(self, name).strip():
                message = f"Address {name} must not be empty."
                raise BadRequestException(message)
