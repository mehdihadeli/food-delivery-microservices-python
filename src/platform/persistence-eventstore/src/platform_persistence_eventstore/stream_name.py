"""Stream naming convention: one stream per aggregate, `<TypeName>-<id>`."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StreamName:
    """Identifies the stream of one aggregate."""

    value: str

    def __post_init__(self) -> None:
        if not self.value.strip():
            message = "A stream name cannot be blank."
            raise ValueError(message)

    @classmethod
    def for_aggregate(cls, aggregate_type: type, aggregate_id: object) -> "StreamName":
        identifier = str(aggregate_id).strip()
        if not identifier:
            message = "An aggregate id cannot be blank."
            raise ValueError(message)
        return cls(f"{aggregate_type.__name__}-{identifier}")

    def __str__(self) -> str:
        return self.value
