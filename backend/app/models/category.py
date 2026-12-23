from __future__ import annotations

from sqlalchemy import Boolean, Index, String, Text, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin


class Category(TimestampMixin, Base):
    __tablename__ = "categories"
    __table_args__ = (Index("ux_categories_name_key", "name_key", unique=True),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    name_key: Mapped[str] = mapped_column(String(450), nullable=False, server_default="")
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean(create_constraint=True, name="ck_categories_is_active"), server_default=true(), nullable=False)
    products: Mapped[list["Product"]] = relationship(back_populates="category", passive_deletes="all")
