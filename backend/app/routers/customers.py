from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_csrf
from app.database import get_db
from app.models import Customer, User
from app.schemas.customer import CustomerCreate, CustomerOut, CustomerPage, CustomerUpdate
from app.services import customers as service

router = APIRouter()


@router.get("", response_model=CustomerPage)
def list_customers(search: str = Query(default="", max_length=200), is_active: bool | None = None, is_final_consumer: bool | None = None,
                   page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=100),
                   sort: Literal["name", "created_at"] = "name", order: Literal["asc", "desc"] = "asc",
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.list_customers(db, search, is_active, page, page_size, sort, order, is_final_consumer)


@router.get("/{customer_id}", response_model=CustomerOut)
def read_customer(customer_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.get_customer(db, customer_id)


@router.post("", response_model=CustomerOut, status_code=201)
def create_customer(body: CustomerCreate, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    if body.name.casefold() == "consumidor final":
        raise HTTPException(status_code=400, detail="El nombre Consumidor final está reservado")
    return service.save_customer(db, Customer(**body.model_dump()))


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: int, body: CustomerUpdate, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    return service.update_customer(db, service.get_customer(db, customer_id), body.model_dump(exclude_unset=True))


@router.delete("/{customer_id}", response_model=CustomerOut)
def deactivate_customer(customer_id: int, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    return service.set_active(db, service.get_customer(db, customer_id), False)


@router.patch("/{customer_id}/activate", response_model=CustomerOut)
def activate_customer(customer_id: int, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    return service.set_active(db, service.get_customer(db, customer_id), True)
