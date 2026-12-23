import re

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Customer


def get_customer(db: Session, customer_id: int) -> Customer:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return customer


def list_customers(db: Session, search: str, is_active: bool | None, page: int, page_size: int, sort: str, order: str, is_final_consumer: bool | None = None):
    query = select(Customer)
    search = search.strip()
    if search:
        needle = search.lower()
        conditions = [func.lower(Customer.name).contains(needle, autoescape=True),
                      func.lower(Customer.phone).contains(needle, autoescape=True),
                      func.lower(Customer.email).contains(needle, autoescape=True)]
        document = re.sub(r"[\s-]", "", search)
        if document:
            conditions.append(Customer.document_number.contains(document, autoescape=True))
        query = query.where(or_(*conditions))
    if is_active is not None:
        query = query.where(Customer.is_active.is_(is_active))
    if is_final_consumer is not None:
        query = query.where(Customer.is_final_consumer.is_(is_final_consumer))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    column = func.lower(Customer.name) if sort == "name" else Customer.created_at
    query = query.order_by(column.desc() if order == "desc" else column.asc(), Customer.id.asc())
    items = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def save_customer(db: Session, customer: Customer):
    try:
        db.add(customer)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "customers.document_number" in str(exc.orig):
            raise HTTPException(status_code=409, detail="Ya existe un cliente con este documento") from exc
        raise
    db.refresh(customer)
    return customer


def update_customer(db: Session, customer: Customer, changes: dict):
    if "name" in changes:
        if changes["name"] is None:
            raise HTTPException(status_code=422, detail="El nombre es obligatorio")
        is_reserved = changes["name"].casefold() == "consumidor final"
        if customer.is_final_consumer and changes["name"] != "Consumidor final":
            raise HTTPException(status_code=400, detail="No se puede cambiar el nombre de Consumidor final")
        if is_reserved and not customer.is_final_consumer:
            raise HTTPException(status_code=400, detail="El nombre Consumidor final está reservado")
    for field, value in changes.items():
        setattr(customer, field, value)
    return save_customer(db, customer)


def set_active(db: Session, customer: Customer, active: bool):
    if customer.is_final_consumer and not active:
        raise HTTPException(status_code=400, detail="No se puede desactivar Consumidor final")
    customer.is_active = active
    return save_customer(db, customer)
