from __future__ import annotations

from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Numeric, String, Text, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin


class Product(TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("purchase_price >= 0", name="ck_products_purchase_price"),
        CheckConstraint("sale_price >= 0", name="ck_products_sale_price"),
        CheckConstraint("stock >= 0", name="ck_products_stock"),
        CheckConstraint("minimum_stock >= 0", name="ck_products_minimum_stock"),
        CheckConstraint("tax_rate BETWEEN 0 AND 100", name="ck_products_tax_rate"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="RESTRICT"), index=True, nullable=False)
    code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    purchase_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    sale_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    stock: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, server_default="0")
    minimum_stock: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, server_default="0")
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default="0")
    price_version: Mapped[int] = mapped_column(nullable=False, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean(create_constraint=True, name="ck_products_is_active"), server_default=true(), nullable=False)
    category: Mapped["Category"] = relationship(back_populates="products")
    invoice_details: Mapped[list["InvoiceDetail"]] = relationship(back_populates="product", passive_deletes="all")
