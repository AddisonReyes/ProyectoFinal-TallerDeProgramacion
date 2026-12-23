from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.schemas.catalog import Cents, Quantity


class SaleItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: int = Field(gt=0)
    quantity: Quantity = Field(gt=0)
    discount: Cents = 0


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: int = Field(gt=0)
    items: Annotated[list[SaleItem], Field(min_length=1, max_length=100)]


class InvoiceCreate(PreviewRequest):
    payment_method: Literal["cash", "card", "transfer"]
    payment_received: Cents | None = None
    quote: str = Field(min_length=1, max_length=50000)

    @model_validator(mode="after")
    def validate_payment(self):
        if self.payment_method == "cash" and self.payment_received is None:
            raise ValueError("Indique el monto recibido en efectivo")
        if self.payment_method != "cash" and self.payment_received is not None:
            raise ValueError("El monto recibido solo se registra para efectivo")
        return self


class LineOut(BaseModel):
    product_id: int
    product_name: str
    quantity: Decimal
    unit_price: int
    tax_rate: Decimal
    tax_amount: int
    discount: int
    total: int


class PreviewOut(BaseModel):
    customer_id: int
    customer_name: str
    lines: list[LineOut]
    subtotal: int
    discount: int
    tax_amount: int
    total: int
    quote: str


class InvoiceOut(BaseModel):
    id: int
    invoice_number: str
    customer_id: int
    customer_name: str
    customer_document: str | None
    customer_phone: str | None
    customer_email: str | None
    customer_address: str | None
    user_id: int
    cashier_name: str
    establishment_name: str
    issued_at: datetime
    payment_method: Literal["cash", "card", "transfer"]
    payment_received: int | None
    change_due: int | None
    status: str
    cancelled_at: datetime | None
    cancellation_reason: str | None
    cancelled_by_user_id: int | None
    cancelled_by_name: str | None
    subtotal: int
    discount: int
    tax_amount: int
    total: int
    lines: list[LineOut]


class CancelInvoice(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=1000)


class InvoiceSummary(BaseModel):
    id: int
    invoice_number: str
    issued_at: datetime
    customer_name: str
    customer_document: str | None
    user_id: int
    cashier_name: str
    total: int
    payment_method: Literal["cash", "card", "transfer"]
    status: Literal["issued", "cancelled"]


class InvoicePage(BaseModel):
    items: list[InvoiceSummary]
    total: int
    page: int
    page_size: int
