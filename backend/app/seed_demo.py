"""Create demonstration records only in an explicitly selected demonstration database."""
import argparse
import os
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.database import SessionLocal
from app.models import Category, Customer, InventoryMovement, Invoice, Product, User

CATEGORIES = ["Demo bebidas", "Demo alimentos"]
PRODUCTS = [
    ("DEMO-001", "Demo agua", "Demo bebidas", 3000, 4500, "18", "20", "4"),
    ("DEMO-002", "Demo café", "Demo bebidas", 12000, 18000, "18", "12", "3"),
    ("DEMO-003", "Demo arroz", "Demo alimentos", 5000, 7200, "0", "30", "5"),
]
CUSTOMERS = ["Cliente demo A", "Cliente demo B", "Cliente demo C"]


def seed(db, username):
    actor = db.scalar(select(User).where(User.username == username, User.role == "admin", User.is_active.is_(True)))
    if not actor:
        raise ValueError("Se requiere un administrador activo existente")
    # Refuse to populate a database containing unrelated business data.
    if (db.scalar(select(Invoice.id).limit(1))
        or db.scalar(select(Product.id).where(~Product.code.like("DEMO-%")).limit(1))
        or db.scalar(select(Category.id).where(~Category.name.like("Demo %")).limit(1))
        or db.scalar(select(Customer.id).where(Customer.is_final_consumer.is_(False), ~Customer.name.like("Cliente demo %")).limit(1))):
        raise ValueError("La base contiene datos ajenos a la demostración")
    categories = {}
    for name in CATEGORIES:
        category = db.scalar(select(Category).where(Category.name_key == name.casefold()))
        if category is None:
            category = Category(name=name, name_key=name.casefold())
            db.add(category)
            db.flush()
        if not category.is_active:
            raise ValueError(f"La categoría {name} está inactiva")
        categories[name] = category
    for name in CUSTOMERS:
        if not db.scalar(select(Customer.id).where(Customer.name == name)):
            db.add(Customer(name=name))
    for code, name, category, purchase, price, tax, stock, minimum in PRODUCTS:
        existing = db.scalar(select(Product).where(Product.code == code))
        if existing:
            if existing.name != name or existing.category_id != categories[category].id:
                raise ValueError(f"El código {code} ya pertenece a otro producto")
            continue
        item = Product(category_id=categories[category].id, code=code, name=name, purchase_price=purchase,
                       sale_price=price, tax_rate=Decimal(tax), stock=Decimal(stock), minimum_stock=Decimal(minimum))
        db.add(item)
        db.flush()
        db.add(InventoryMovement(product_id=item.id, user_id=actor.id, movement_type="initial",
                                 quantity=Decimal(stock), previous_stock=Decimal("0"), resulting_stock=Decimal(stock),
                                 reason="Inventario inicial de demostración"))
    db.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", required=True, help="Confirma el uso de una base de demostración")
    parser.add_argument("--admin", required=True, help="Usuario administrador activo, creado previamente")
    args = parser.parse_args()
    database_url = os.environ.get("DATABASE_URL")
    if os.environ.get("POS_DEMO") != "1" or not database_url:
        raise SystemExit("Configure POS_DEMO=1 y DATABASE_URL de una base SQLite de demostración")
    url = make_url(database_url)
    if url.drivername != "sqlite" or not url.database:
        raise SystemExit("Configure POS_DEMO=1 y DATABASE_URL de una base SQLite de demostración")
    path = Path(url.database)
    if not path.is_absolute() or not path.name.lower().startswith("demo") or not path.is_file():
        raise SystemExit("La base migrada debe existir y su nombre debe comenzar por demo")
    try:
        with SessionLocal() as db:
            seed(db, args.admin)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print("Datos de demostración disponibles; no se crearon facturas ni usuarios.")


if __name__ == "__main__":
    main()
