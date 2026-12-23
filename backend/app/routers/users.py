from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hasher, require_admin, require_admin_csrf
from app.database import get_db
from app.models import AuthSession, User
from app.schemas.auth import UserCreate, UserOut, UserUpdate

router = APIRouter()


def lock_writes(db: Session, actor_id: int, actor_version: int):
    if db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    db.expire_all()
    actor = db.get(User, actor_id)
    if not actor or not actor.is_active or actor.role != "admin" or actor.session_version != actor_version:
        raise HTTPException(status_code=403, detail="Acceso denegado")


def get_user(db: Session, user_id: int):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return user


@router.get("")
def list_users(search: str = Query(default="", max_length=100), role: Literal["admin", "cashier"] | None = None,
               is_active: bool | None = None, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
               actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    query = select(User)
    if search:
        query = query.where(or_(User.username.contains(search, autoescape=True), User.full_name.contains(search, autoescape=True)))
    if role is not None:
        query = query.where(User.role == role)
    if is_active is not None:
        query = query.where(User.is_active == is_active)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    users = db.scalars(query.order_by(User.id).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [UserOut.model_validate(u) for u in users], "total": total, "page": page, "page_size": page_size}


@router.get("/{user_id}", response_model=UserOut)
def read_user(user_id: int, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    return get_user(db, user_id)


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, actor: User = Depends(require_admin_csrf), db: Session = Depends(get_db)):
    lock_writes(db, actor.id, actor.session_version)
    user = User(username=body.username, full_name=body.full_name, role=body.role, password_hash=hasher.hash(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="El nombre de usuario ya existe")
    db.refresh(user)
    return user


def update_user(db: Session, actor_id: int, actor_version: int, user_id: int, changes: dict):
    lock_writes(db, actor_id, actor_version)
    user = get_user(db, user_id)
    if any(value is None for value in changes.values()):
        raise HTTPException(status_code=422, detail="Los valores no pueden ser nulos")
    new_active = changes.get("is_active", user.is_active)
    new_role = changes.get("role", user.role)
    if actor_id == user.id and not new_active:
        raise HTTPException(status_code=400, detail="No puede desactivarse a sí mismo")
    if user.is_active and user.role == "admin" and (not new_active or new_role != "admin"):
        count = db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.is_active.is_(True)))
        if count <= 1:
            raise HTTPException(status_code=400, detail="Debe existir al menos un administrador activo")
    invalidate = (new_active != user.is_active or new_role != user.role or "password" in changes)
    if "password" in changes:
        user.password_hash = hasher.hash(changes.pop("password"))
    for key, value in changes.items():
        setattr(user, key, value)
    if invalidate:
        user.session_version += 1
        db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="El nombre de usuario ya existe")
    db.refresh(user)
    return user


@router.patch("/{user_id}", response_model=UserOut)
def patch_user(user_id: int, body: UserUpdate, actor: User = Depends(require_admin_csrf), db: Session = Depends(get_db)):
    return update_user(db, actor.id, actor.session_version, user_id, body.model_dump(exclude_unset=True))


@router.delete("/{user_id}", response_model=UserOut)
def deactivate_user(user_id: int, actor: User = Depends(require_admin_csrf), db: Session = Depends(get_db)):
    return update_user(db, actor.id, actor.session_version, user_id, {"is_active": False})
