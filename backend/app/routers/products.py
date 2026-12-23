from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_admin, require_admin_csrf
from app.database import get_db
from app.models import InventoryMovement, User
from app.schemas.catalog import MovementOut, MovementPage, ProductCreate, ProductOut, ProductPage, ProductUpdate, StockAdjustment
from app.services import catalog

router = APIRouter()


@router.get("", response_model=ProductPage, response_model_exclude_unset=True)
def list_products(search: str = Query(default="", max_length=200), category_id: int | None = Query(default=None, gt=0),
                  is_active: bool | None = None, availability: Literal["out_of_stock", "low_stock", "available"] | None = None,
                  low_stock: bool | None = None, page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=100),
                  sort: Literal["name", "price", "stock"] = "name", order: Literal["asc", "desc"] = "asc",
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return catalog.list_products(db, user, search, category_id, is_active, availability, low_stock, page, page_size, sort, order)


@router.get("/{product_id}", response_model=ProductOut, response_model_exclude_unset=True)
def get_product(product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return catalog.product_out(catalog.product(db, product_id), user.role == "admin")


@router.post("", response_model=ProductOut, status_code=201)
def create_product(body: ProductCreate, user: User = Depends(require_admin_csrf), db: Session = Depends(get_db)):
    return catalog.create_product(db, user, body.model_dump())


@router.patch("/{product_id}", response_model=ProductOut)
def update_product(product_id: int, body: ProductUpdate, user: User = Depends(require_admin_csrf), db: Session = Depends(get_db)):
    return catalog.update_product(db, user, product_id, body.model_dump(exclude_unset=True))


@router.delete("/{product_id}", response_model=ProductOut)
def deactivate_product(product_id: int, user: User = Depends(require_admin_csrf), db: Session = Depends(get_db)):
    return catalog.product_active(db, user, product_id, False)


@router.patch("/{product_id}/activate", response_model=ProductOut)
def activate_product(product_id: int, user: User = Depends(require_admin_csrf), db: Session = Depends(get_db)):
    return catalog.product_active(db, user, product_id, True)


@router.post("/{product_id}/stock-adjustments", response_model=MovementOut, status_code=201)
def adjust_stock(product_id: int, body: StockAdjustment, user: User = Depends(require_admin_csrf), db: Session = Depends(get_db)):
    return catalog.adjust_stock(db, user, product_id, body.movement_type, body.quantity, body.reason)


@router.get("/{product_id}/stock-movements", response_model=MovementPage)
def stock_movements(product_id: int, page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=100),
                    user: User = Depends(require_admin), db: Session = Depends(get_db)):
    catalog.product(db, product_id)
    query = select(InventoryMovement).where(InventoryMovement.product_id == product_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(query.order_by(InventoryMovement.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": items, "total": total, "page": page, "page_size": page_size}
