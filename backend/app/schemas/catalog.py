from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Quantity = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=3)]
Rate = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]
Cents = Annotated[int, Field(strict=True, ge=0, le=99999999999999)]


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=1000)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value):
        return " ".join(value.split()) if isinstance(value, str) else value

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value):
        return value.strip() or None if isinstance(value, str) else value


class CategoryUpdate(CategoryCreate):
    name: str | None = Field(default=None, min_length=1, max_length=150)


class CategoryOut(BaseModel):
    id: int
    name: str
    description: str | None
    is_active: bool
    product_count: int
    created_at: datetime
    updated_at: datetime


class ProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category_id: int = Field(gt=0)
    code: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    purchase_price: Cents = 0
    sale_price: Cents
    initial_stock: Quantity = Decimal("0")
    minimum_stock: Quantity = Decimal("0")
    tax_rate: Rate = Decimal("0")

    @field_validator("code", "name", mode="before")
    @classmethod
    def normalize_required(cls, value):
        return " ".join(value.split()) if isinstance(value, str) else value

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value):
        return value.strip() or None if isinstance(value, str) else value


class ProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category_id: int | None = Field(default=None, gt=0)
    code: str | None = Field(default=None, min_length=1, max_length=100)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    purchase_price: Cents | None = None
    sale_price: Cents | None = None
    minimum_stock: Quantity | None = None
    tax_rate: Rate | None = None

    @field_validator("code", "name", mode="before")
    @classmethod
    def normalize_required(cls, value):
        return " ".join(value.split()) if isinstance(value, str) else value

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value):
        return value.strip() or None if isinstance(value, str) else value


class ProductOut(BaseModel):
    id: int
    category_id: int
    category_name: str
    code: str
    name: str
    description: str | None
    purchase_price: int | None = None
    sale_price: int
    stock: Decimal
    minimum_stock: Decimal
    tax_rate: Decimal
    availability: Literal["out_of_stock", "low_stock", "available"]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class StockAdjustment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    movement_type: Literal["entry", "exit", "correction"]
    quantity: Quantity
    reason: str = Field(min_length=1, max_length=1000)

    @field_validator("reason", mode="before")
    @classmethod
    def clean_reason(cls, value):
        return value.strip() if isinstance(value, str) else value


class MovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    invoice_id: int | None
    user_id: int
    movement_type: Literal["initial", "entry", "exit", "correction"]
    quantity: Decimal
    previous_stock: Decimal
    resulting_stock: Decimal
    reason: str
    created_at: datetime


class CategoryPage(BaseModel):
    items: list[CategoryOut]
    total: int
    page: int
    page_size: int


class ProductPage(BaseModel):
    items: list[ProductOut]
    total: int
    page: int
    page_size: int


class MovementPage(BaseModel):
    items: list[MovementOut]
    total: int
    page: int
    page_size: int
