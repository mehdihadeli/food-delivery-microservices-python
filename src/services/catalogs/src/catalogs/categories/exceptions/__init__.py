"""Category application and domain errors."""

from catalogs.categories.exceptions.application.category_not_found_exception import (
    CategoryNotFoundException,
)

__all__ = ["CategoryNotFoundException"]
