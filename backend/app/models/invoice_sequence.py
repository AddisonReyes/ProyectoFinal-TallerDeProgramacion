from sqlalchemy import CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class InvoiceSequence(Base):
    __tablename__ = "invoice_sequence"
    __table_args__ = (CheckConstraint("id = 1 AND last_number >= 0", name="ck_invoice_sequence_singleton"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    last_number: Mapped[int] = mapped_column(nullable=False)
