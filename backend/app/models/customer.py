from __future__ import annotations

from sqlalchemy import Boolean, Index, String, Text, false, text, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin


class Customer(TimestampMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (
        Index("ux_customers_document_number", "document_number", unique=True, sqlite_where=text("document_number IS NOT NULL")),
        Index("ux_customers_final_consumer", "is_final_consumer", unique=True, sqlite_where=text("is_final_consumer = 1")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    document_number: Mapped[str | None] = mapped_column(String(30))
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean(create_constraint=True, name="ck_customers_is_active"), server_default=true(), nullable=False)
    is_final_consumer: Mapped[bool] = mapped_column(Boolean, server_default=false(), nullable=False)
    invoices: Mapped[list["Invoice"]] = relationship(back_populates="customer", passive_deletes="all")
