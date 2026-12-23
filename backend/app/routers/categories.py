from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_admin_csrf
from app.database import get_db
from app.models import User
from app.schemas.catalog import CategoryCreate, CategoryOut, CategoryPage, CategoryUpdate
from app.services import catalog

router = APIRouter()


@router.get("", response_model=CategoryPage)
def list_categories(search: str = Query(default="", max_length=150), is_active: bool | None = None,
                    page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=100),
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return catalog.list_categories(db, search, is_active, page, page_size)


@router.get("/{category_id}", response_model=CategoryOut)
def get_category(category_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return catalog.category_out(db, catalog.category(db, category_id))


@router.post("", response_model=CategoryOut, status_code=201)
def create_category(body: CategoryCreate, user: User = Depends(require_admin_csrf), db: Session = Depends(get_db)):
    return catalog.save_category(db, user, body.model_dump())


@router.patch("/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, body: CategoryUpdate, user: User = Depends(require_admin_csrf), db: Session = Depends(get_db)):
    return catalog.save_category(db, user, body.model_dump(exclude_unset=True), category_id)


@router.delete("/{category_id}", response_model=CategoryOut)
def deactivate_category(category_id: int, user: User = Depends(require_admin_csrf), db: Session = Depends(get_db)):
    return catalog.category_active(db, user, category_id, False)


@router.patch("/{category_id}/activate", response_model=CategoryOut)
def activate_category(category_id: int, user: User = Depends(require_admin_csrf), db: Session = Depends(get_db)):
    return catalog.category_active(db, user, category_id, True)
