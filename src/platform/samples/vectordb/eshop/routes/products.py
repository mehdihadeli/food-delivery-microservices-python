"""Product listing endpoint."""

from fastapi import APIRouter

from eshop.catalog import PRODUCTS
from eshop.models.product import Product

router = APIRouter()


@router.get("/products")
async def list_products() -> list[Product]:
    return list(PRODUCTS)
