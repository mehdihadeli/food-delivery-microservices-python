"""Brand application and domain errors."""

from catalogs.brands.exceptions.application.brand_not_found_exception import (
    BrandNotFoundException,
)

__all__ = ["BrandNotFoundException"]
