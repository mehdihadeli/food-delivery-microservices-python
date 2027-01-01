from typing import Protocol

import pytest

from platform_testing import assert_not_received, assert_received, substitute_for


class Mailer(Protocol):
    async def send(self, to: str, subject: str) -> bool: ...

    def count(self) -> int: ...


async def should_return_configured_value_when_awaiting_an_async_method() -> None:
    mailer = substitute_for(Mailer, send=True, count=3)

    assert await mailer.send("a@test.com", "hi") is True
    assert mailer.count() == 3


def should_reject_unknown_members_when_substituting() -> None:
    mailer = substitute_for(Mailer)

    with pytest.raises(AttributeError):
        mailer.missing()  # ty: ignore[missing-attribute]


def should_reject_wrong_arguments_when_calling_a_substitute() -> None:
    mailer = substitute_for(Mailer)

    with pytest.raises(TypeError):
        mailer.count(1)  # ty: ignore[too-many-positional-arguments]


async def should_verify_calls_when_asserting_received() -> None:
    mailer = substitute_for(Mailer, send=True)

    await mailer.send("a@test.com", "hi")
    await mailer.send("b@test.com", "hi")

    assert_received(mailer.send)
    assert_received(mailer.send, times=2)
    assert_received(mailer.send, "a@test.com", "hi", times=1)
    assert_not_received(mailer.count)


async def should_fail_when_expected_call_did_not_happen() -> None:
    mailer = substitute_for(Mailer, send=True)
    await mailer.send("a@test.com", "hi")

    with pytest.raises(AssertionError, match="Expected 1 call"):
        assert_received(mailer.send, "other@test.com", "hi", times=1)
    with pytest.raises(AssertionError, match="Expected a call"):
        assert_received(mailer.count)
