from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models import Category, InventoryMovement, Product, User
from app.services.transactions import begin_write, finish_write, historical_time


def lock_admin(db: Session, actor: User):
    actor_id, version = actor.id, actor.session_version
    if db.bind.dialect.name == "sqlite":
        begin_write(db)
    db.expire_all()
    current = db.get(User, actor_id)
    if not current or not current.is_active or current.role != "admin" or current.session_version != version:
        raise HTTPException(status_code=403, detail="Acceso denegado")
    return actor_id


def commit(db: Session):
    try:
        finish_write(db)
    except IntegrityError as exc:
        db.rollback()
        if "categories.name" in str(exc.orig):
            raise HTTPException(status_code=409, detail="Ya existe una categoría con ese nombre") from exc
        if "products.code" in str(exc.orig):
            raise HTTPException(status_code=409, detail="Ya existe un producto con ese código") from exc
        raise


def category(db: Session, category_id: int, active=False):
    result = db.get(Category, category_id)
    if not result:
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    if active and not result.is_active:
        raise HTTPException(status_code=400, detail="La categoría debe estar activa")
    return result


def product(db: Session, product_id: int):
    result = db.get(Product, product_id)
    if not result:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return result


def category_out(db: Session, item: Category, count: int | None = None):
    if count is None:
        count = db.scalar(select(func.count()).select_from(Product).where(Product.category_id == item.id))
    return {"id": item.id, "name": item.name, "description": item.description, "is_active": item.is_active,
            "product_count": count, "created_at": item.created_at, "updated_at": item.updated_at}


def list_categories(db: Session, search: str, is_active: bool | None, page: int, page_size: int):
    query = select(Category)
    if search.strip():
        query = query.where(Category.name_key.contains(" ".join(search.split()).casefold(), autoescape=True))
    if is_active is not None:
        query = query.where(Category.is_active.is_(is_active))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(query.order_by(Category.name_key, Category.id).offset((page - 1) * page_size).limit(page_size)).all()
    counts = dict(db.execute(select(Product.category_id, func.count(Product.id))
                             .where(Product.category_id.in_([item.id for item in items]))
                             .group_by(Product.category_id)).all()) if items else {}
    return {"items": [category_out(db, item, counts.get(item.id, 0)) for item in items], "total": total, "page": page, "page_size": page_size}


def save_category(db: Session, actor: User, data: dict, category_id: int | None = None):
    lock_admin(db, actor)
    item = category(db, category_id) if category_id is not None else Category()
    if "name" in data:
        if data["name"] is None:
            raise HTTPException(status_code=422, detail="El nombre es obligatorio")
        item.name = data.pop("name")
        item.name_key = item.name.casefold()
    for key, value in data.items():
        setattr(item, key, value)
    db.add(item)
    commit(db)
    db.refresh(item)
    return category_out(db, item)


def category_active(db: Session, actor: User, category_id: int, active: bool):
    lock_admin(db, actor)
    item = category(db, category_id)
    if not active and db.scalar(select(Product.id).where(Product.category_id == item.id, Product.is_active.is_(True)).limit(1)):
        raise HTTPException(status_code=400, detail="La categoría tiene productos activos")
    item.is_active = active
    commit(db)
    return category_out(db, item)


def availability(item: Product):
    if item.stock == 0:
        return "out_of_stock"
    return "low_stock" if item.stock <= item.minimum_stock else "available"


def product_out(item: Product, admin: bool):
    result = {"id": item.id, "category_id": item.category_id, "category_name": item.category.name,
              "code": item.code, "name": item.name, "description": item.description,
              "sale_price": int(item.sale_price), "stock": item.stock, "minimum_stock": item.minimum_stock,
              "tax_rate": item.tax_rate, "availability": availability(item), "is_active": item.is_active,
              "created_at": item.created_at, "updated_at": item.updated_at}
    if admin:
        result["purchase_price"] = int(item.purchase_price)
    return result


def list_products(db: Session, user: User, search: str, category_id: int | None, is_active: bool | None,
                  state: str | None, low_stock: bool | None, page: int, page_size: int, sort: str, order: str):
    query = select(Product)
    if search.strip():
        term = search.strip().lower()
        query = query.where(or_(func.lower(Product.code).contains(term, autoescape=True), func.lower(Product.name).contains(term, autoescape=True)))
    if category_id is not None:
        query = query.where(Product.category_id == category_id)
    if is_active is not None:
        query = query.where(Product.is_active.is_(is_active))
    if state == "out_of_stock":
        query = query.where(Product.stock == 0)
    elif state == "low_stock":
        query = query.where(Product.stock > 0, Product.stock <= Product.minimum_stock)
    elif state == "available":
        query = query.where(Product.stock > Product.minimum_stock)
    if low_stock is not None:
        low = (Product.stock > 0) & (Product.stock <= Product.minimum_stock)
        query = query.where(low if low_stock else ~low)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    column = {"name": func.lower(Product.name), "price": Product.sale_price, "stock": Product.stock}[sort]
    items = db.scalars(query.options(joinedload(Product.category)).order_by(column.desc() if order == "desc" else column.asc(), Product.id).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [product_out(item, user.role == "admin") for item in items], "total": total, "page": page, "page_size": page_size}


def create_product(db: Session, actor: User, data: dict, *, created_at=None):
    created_at = historical_time(db, created_at)
    actor_id = lock_admin(db, actor)
    category(db, data["category_id"], active=True)
    initial = data.pop("initial_stock")
    item = Product(**data, stock=initial)
    if created_at is not None:
        item.created_at = item.updated_at = created_at
    db.add(item)
    try:
        db.flush()
        if initial > 0:
            movement = InventoryMovement(product_id=item.id, user_id=actor_id, movement_type="initial", quantity=initial,
                                         previous_stock=Decimal("0"), resulting_stock=initial, reason="Inventario inicial")
            if created_at is not None:
                movement.created_at = created_at
            db.add(movement)
        commit(db)
    except IntegrityError as exc:
        db.rollback()
        if "products.code" in str(exc.orig):
            raise HTTPException(status_code=409, detail="Ya existe un producto con ese código") from exc
        raise
    db.refresh(item)
    return product_out(item, True)


def update_product(db: Session, actor: User, product_id: int, data: dict):
    lock_admin(db, actor)
    item = product(db, product_id)
    for key, value in data.items():
        if value is None and key != "description":
            raise HTTPException(status_code=422, detail=f"El campo {key} es obligatorio")
    if "category_id" in data:
        category(db, data["category_id"], active=True)
    for key, value in data.items():
        setattr(item, key, value)
    commit(db)
    db.refresh(item)
    return product_out(item, True)


def product_active(db: Session, actor: User, product_id: int, active: bool):
    lock_admin(db, actor)
    item = product(db, product_id)
    if active:
        category(db, item.category_id, active=True)
    item.is_active = active
    commit(db)
    db.refresh(item)
    return product_out(item, True)


def adjust_stock(db: Session, actor: User, product_id: int, movement_type: str, quantity: Decimal, reason: str, *, occurred_at=None):
    occurred_at = historical_time(db, occurred_at)
    actor_id = lock_admin(db, actor)
    item = product(db, product_id)
    if occurred_at is not None:
        latest = db.scalar(select(func.max(InventoryMovement.created_at)).where(InventoryMovement.product_id == product_id))
        if latest is not None and latest > occurred_at:
            raise ValueError("El ajuste no puede preceder al último movimiento de inventario")
    if movement_type in {"entry", "exit"} and quantity <= 0:
        raise HTTPException(status_code=422, detail="La cantidad debe ser mayor que cero")
    previous = item.stock
    result = previous + quantity if movement_type == "entry" else previous - quantity if movement_type == "exit" else quantity
    if result < 0:
        raise HTTPException(status_code=400, detail="El ajuste produciría inventario negativo")
    if result > Decimal("99999999999.999"):
        raise HTTPException(status_code=400, detail="El inventario excede el máximo permitido")
    item.stock = result
    movement = InventoryMovement(product_id=item.id, user_id=actor_id, movement_type=movement_type, quantity=quantity,
                                 previous_stock=previous, resulting_stock=result, reason=reason)
    if occurred_at is not None:
        movement.created_at = occurred_at
    db.add(movement)
    commit(db)
    db.refresh(movement)
    return movement
