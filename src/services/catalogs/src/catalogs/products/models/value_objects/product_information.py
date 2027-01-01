from dataclasses import dataclass

from catalogs.shared.value_objects import require_text
from platform_core.domain.value_objects import ValueObject


@dataclass(frozen=True, slots=True)
class ProductInformation(ValueObject):
    title: str
    content: str

    def __post_init__(self) -> None:
        require_text(self.title, "title")
        require_text(self.content, "content")
