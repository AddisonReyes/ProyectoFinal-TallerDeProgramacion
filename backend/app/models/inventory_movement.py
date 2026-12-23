from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        CheckConstraint("movement_type IN ('initial', 'entry', 'exit', 'correction')", name="ck_inventory_movement_type"),
        CheckConstraint("quantity >= 0 AND (movement_type = 'correction' OR quantity > 0)", name="ck_inventory_quantity"),
        CheckConstraint("previous_stock >= 0 AND resulting_stock >= 0", name="ck_inventory_nonnegative"),
        CheckConstraint("length(trim(reason)) > 0", name="ck_inventory_reason"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True)
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    movement_type: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    previous_stock: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    resulting_stock: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.current_timestamp())
