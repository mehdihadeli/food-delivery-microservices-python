from collections.abc import Awaitable, Callable

from catalogs.products.dtos.v1.product_dto import ProductDto
from catalogs.products.dtos.v1.product_view_dto import ProductViewDto
from catalogs.products.models import Product, ProductColor, ProductType, ProductView

ProductFactory = Callable[..., Awaitable[Product]]

# The ids registered by the `checker` fixture in conftest.py.
BRAND_ID = 11
CATEGORY_ID = 12
SUPPLIER_ID = 13


async def should_map_every_product_column_when_dto_is_built_from_a_product(
    make_product: ProductFactory,
) -> None:
    product = await make_product()

    dto = ProductDto.model_validate(product)

    assert dto.id == 1
    assert dto.name == "Green tea"
    assert dto.product_type is ProductType.FOOD
    assert dto.color is ProductColor.BLUE
    assert (dto.width, dto.height, dto.depth) == (1, 2, 3)
    assert dto.available_stock == 10
    assert (dto.category_id, dto.supplier_id, dto.brand_id) == (CATEGORY_ID, SUPPLIER_ID, BRAND_ID)
    assert dto.images == []


def should_map_view_columns_when_dto_is_built_from_a_product_view() -> None:
    view = ProductView(
        product_id=1,
        product_name="Green tea",
        category_id=2,
        category_name="Drinks",
        supplier_id=3,
        supplier_name=None,
        brand_id=4,
        brand_name="Acme",
    )

    dto = ProductViewDto.model_validate(view)

    assert dto.product_name == "Green tea"
    assert dto.supplier_name is None
    assert dto.brand_name == "Acme"
