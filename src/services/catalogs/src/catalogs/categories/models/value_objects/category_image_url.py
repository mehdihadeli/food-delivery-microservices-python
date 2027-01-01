from dataclasses import dataclass

from catalogs.shared.value_objects import NonBlankText


@dataclass(frozen=True, slots=True)
class CategoryImageUrl(NonBlankText):
    pass
