from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, func, text, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin


class Invoice(TimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint("subtotal >= 0", name="ck_invoices_subtotal"),
        CheckConstraint("discount >= 0", name="ck_invoices_discount"),
        CheckConstraint("tax_amount >= 0", name="ck_invoices_tax_amount"),
        CheckConstraint("total >= 0", name="ck_invoices_total"),
        CheckConstraint("payment_method IN ('cash', 'card', 'transfer')", name="ck_invoices_payment_method"),
        CheckConstraint("status IN ('issued', 'cancelled')", name="ck_invoices_status"),
        CheckConstraint("(status = 'issued' AND cancelled_at IS NULL) OR (status = 'cancelled' AND cancelled_at IS NOT NULL)", name="ck_invoices_cancelled_at"),
        Index("ux_invoices_idempotency_key", "idempotency_key", unique=True, sqlite_where=text("idempotency_key IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_number: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.current_timestamp(), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    discount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, server_default="0")
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="issued")
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancellation_reason: Mapped[str | None] = mapped_column(String(1000))
    cancelled_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    cancelled_by_name: Mapped[str | None] = mapped_column(String(200))
    is_sealed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    request_hash: Mapped[str | None] = mapped_column(String(64))
    payment_received: Mapped[int | None] = mapped_column(Integer)
    change_due: Mapped[int | None] = mapped_column(Integer)
    customer_name: Mapped[str | None] = mapped_column(String(200))
    customer_document: Mapped[str | None] = mapped_column(String(30))
    customer_phone: Mapped[str | None] = mapped_column(String(30))
    customer_email: Mapped[str | None] = mapped_column(String(255))
    customer_address: Mapped[str | None] = mapped_column(String(1000))
    cashier_name: Mapped[str | None] = mapped_column(String(200))
    establishment_name: Mapped[str | None] = mapped_column(String(200))
    customer: Mapped["Customer"] = relationship(back_populates="invoices")
    user: Mapped["User"] = relationship(back_populates="invoices", foreign_keys=[user_id])
    details: Mapped[list["InvoiceDetail"]] = relationship(back_populates="invoice", passive_deletes="all", order_by="InvoiceDetail.id")
