from dataclasses import dataclass

from catalogs.shared.value_objects import PositiveId


@dataclass(frozen=True, slots=True)
class SupplierId(PositiveId):
    pass
