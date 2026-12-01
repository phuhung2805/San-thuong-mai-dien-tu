from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class ProfileEdit(BaseModel):
    shop_name: Name | None = None
    address: Name | None = None
    description: str | None = Field(default=None, max_length=5000)
    phone: str | None = Field(default=None, max_length=50)
    logo: str | None = Field(default=None, max_length=2048)


class ProductEdit(BaseModel):
    name: Name | None = None
    description: str | None = None
    price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    original_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    category: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] | None = None
    category_id: int | None = Field(default=None, gt=0)
    images: str | list[str] | None = None


class VisibilityEdit(BaseModel):
    is_visible: bool


class StockEdit(BaseModel):
    variant_id: int | None = Field(default=None, gt=0)
    stock_quantity: int | None = Field(default=None, ge=0, le=2_147_483_647)
    delta: int | None = Field(default=None, ge=-2_147_483_647, le=2_147_483_647)
    reason: Reason | None = None

    @model_validator(mode="after")
    def exactly_one_operation(self):
        if (self.stock_quantity is None) == (self.delta is None):
            raise ValueError("Cần cung cấp số tồn mới hoặc mức điều chỉnh.")
        return self


class RejectInput(BaseModel):
    reason: Reason
