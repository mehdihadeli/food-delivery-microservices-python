"""Event store failures."""

from platform_core.exceptions import ConflictException


class WrongExpectedVersionException(ConflictException):
    """The stream is not at the revision the writer expected: someone appended in between."""

    def __init__(self, stream_id: str, expected: object, actual: object | None) -> None:
        super().__init__(
            f"Wrong expected version for stream '{stream_id}': expected {expected}, "
            f"actual {actual}."
        )
        self.stream_id = stream_id
        self.expected = expected
        self.actual = actual
