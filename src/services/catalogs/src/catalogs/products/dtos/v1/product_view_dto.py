from pydantic import BaseModel, ConfigDict, Field


class ProductViewDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_id: int = Field(description="Product id.")
    product_name: str = Field(description="Product name.")
    category_id: int = Field(description="Category id.")
    category_name: str = Field(description="Category name.")
    supplier_id: int = Field(description="Supplier id.")
    supplier_name: str | None = Field(description="Supplier name.")
    brand_id: int = Field(description="Brand id.")
    brand_name: str = Field(description="Brand name.")
