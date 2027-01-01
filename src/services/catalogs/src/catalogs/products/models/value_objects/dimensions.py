from dataclasses import dataclass

from catalogs.shared.value_objects import require_positive
from platform_core.domain.value_objects import ValueObject


@dataclass(frozen=True, slots=True)
class Dimensions(ValueObject):
    width: int
    height: int
    depth: int

    def __post_init__(self) -> None:
        require_positive(self.width, "width")
        require_positive(self.height, "height")
        require_positive(self.depth, "depth")
