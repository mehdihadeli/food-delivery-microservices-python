from pydantic import BaseModel, ConfigDict, Field


class ProductImageDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Image id.")
    image_url: str = Field(description="Location of the image.")
    is_main: bool = Field(description="Whether this is the product's main image.")
    product_id: int = Field(description="Id of the product the image belongs to.")
