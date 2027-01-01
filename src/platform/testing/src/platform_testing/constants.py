"""Identities and defaults shared by every test (mirrors the .NET `Tests.Shared.Constants`)."""

from dataclasses import dataclass

DEFAULT_TIMEOUT_SECONDS = 180.0
"""Upper bound for container start-up and for waiting on asynchronous effects."""

TEST_BASE_URL = "http://test"
"""Base URL of the in-process ASGI transport; the host is never resolved."""


@dataclass(frozen=True, slots=True)
class FakeUser:
    """An identity a `FakeJwtIssuer` can issue tokens for."""

    user_id: str
    user_name: str
    email: str
    password: str
    role: str


ADMIN_USER = FakeUser(
    user_id="4073f0f0-855a-48e6-9168-d4e20f1d2839",
    user_name="mehdi",
    email="mehdi@test.com",
    password="123456",  # noqa: S106 - fake credential for a fake identity provider
    role="admin",
)

NORMAL_USER = FakeUser(
    user_id="5073f0f0-855a-48e6-9168-d4e20f1d2840",
    user_name="mehdi2",
    email="mehdi2@test.com",
    password="123456",  # noqa: S106 - fake credential for a fake identity provider
    role="user",
)
