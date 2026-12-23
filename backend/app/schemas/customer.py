import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class CustomerFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    document_number: str | None = Field(default=None, max_length=30)
    phone: str | None = Field(default=None, max_length=30)
    email: EmailStr | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=1000)

    @field_validator("name", mode="before")
    @classmethod
    def clean_name(cls, value):
        if isinstance(value, str):
            value = " ".join(value.split())
        if not value:
            raise ValueError("El nombre es obligatorio")
        return value

    @field_validator("document_number", "phone", "email", "address", mode="before")
    @classmethod
    def clean_optional(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("document_number", mode="before")
    @classmethod
    def normalize_document(cls, value):
        if value is None:
            return None
        if isinstance(value, str):
            value = re.sub(r"[\s-]", "", value)
            if not value:
                return None
            if not re.fullmatch(r"(?:[0-9]{9}|[0-9]{11})", value):
                raise ValueError("La cédula debe tener 11 dígitos o el RNC 9 dígitos")
        return value


class CustomerCreate(CustomerFields):
    pass


class CustomerUpdate(CustomerFields):
    name: str | None = Field(default=None, min_length=1, max_length=200)


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    document_number: str | None
    phone: str | None
    email: str | None
    address: str | None
    is_active: bool
    is_final_consumer: bool
    created_at: datetime
    updated_at: datetime


class CustomerPage(BaseModel):
    items: list[CustomerOut]
    total: int
    page: int
    page_size: int
