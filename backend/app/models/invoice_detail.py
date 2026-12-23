from __future__ import annotations

from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class InvoiceDetail(Base):
    __tablename__ = "invoice_details"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_invoice_details_quantity"),
        CheckConstraint("unit_price >= 0", name="ck_invoice_details_unit_price"),
        CheckConstraint("tax_rate BETWEEN 0 AND 100", name="ck_invoice_details_tax_rate"),
        CheckConstraint("tax_amount >= 0", name="ck_invoice_details_tax_amount"),
        CheckConstraint("discount >= 0", name="ck_invoice_details_discount"),
        CheckConstraint("total >= 0", name="ck_invoice_details_total"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"), index=True, nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), index=True, nullable=False)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    discount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, server_default="0")
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    invoice: Mapped["Invoice"] = relationship(back_populates="details")
    product: Mapped["Product"] = relationship(back_populates="invoice_details")
