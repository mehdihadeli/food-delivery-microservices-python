from fastapi import APIRouter, HTTPException

from eshop.catalog import PRODUCTS
from eshop.models.product import Product


def create_products_router() -> APIRouter:
    router = APIRouter(prefix="/products")

    @router.get("")
    async def list_products() -> list[Product]:
        return list(PRODUCTS)

    @router.get("/{product_id}")
    async def get_product(product_id: int) -> Product:
        for product in PRODUCTS:
            if product.id == product_id:
                return product
        raise HTTPException(status_code=404, detail="Product not found")

    return router
