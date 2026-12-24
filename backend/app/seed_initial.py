"""Populate an empty, migrated SQLite database with a fictional minimarket.

Run explicitly with ``python -m app.seed_initial``. Never runs at application startup.
"""
import argparse
import calendar
import sys
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from getpass import getpass
from pathlib import Path
from random import Random

from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url

from app.core.security import hasher, secret
from app.database import DATABASE_URL, SessionLocal
from app.models import Category, Customer, InventoryMovement, Invoice, InvoiceDetail, InvoiceSequence, Product, User
from app.schemas.invoice import InvoiceCreate, PreviewRequest
from app.seed_catalog import CASHIERS, CATALOG, FIRST_NAMES, LAST_NAMES
from app.services import cancellation, catalog, invoices
from app.services.transactions import managed_transaction

VERSION = "minimarket-2026-01"
SCHEMA_VERSION = "20261224_07"
SEED = 20261224
REASONS = ("Error en la cantidad", "Producto incorrecto", "Solicitud del cliente",
           "Error en el método de pago", "Factura emitida por equivocación")


def preflight(db):
    """Check all preconditions while the caller owns the transaction or is read-only."""
    if db.bind.dialect.name != "sqlite":
        raise ValueError("El seeder requiere SQLite")
    tables = set(db.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).scalars())
    if not {"seed_versions", "alembic_version"}.issubset(tables):
        raise ValueError("Faltan migraciones; ejecute alembic upgrade head")
    if db.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none() != SCHEMA_VERSION:
        raise ValueError("La versión de migraciones no corresponde al seeder; ejecute alembic upgrade head")
    if db.execute(text("SELECT 1 FROM seed_versions WHERE version = :version"), {"version": VERSION}).first():
        return {"completed": True}
    if db.execute(text("SELECT 1 FROM seed_versions LIMIT 1")).first():
        raise ValueError("Existe otra versión del seeder; se requiere revisión manual")
    for model in (Category, Product, Invoice, InvoiceDetail, InventoryMovement):
        if db.scalar(select(model.id).limit(1)) is not None:
            raise ValueError("La base contiene datos comerciales; no se realizará ningún cambio")
    customers = db.scalars(select(Customer)).all()
    if len(customers) != 1 or not customers[0].is_final_consumer or not customers[0].is_active or customers[0].name != "Consumidor final":
        raise ValueError("Se requiere únicamente el Consumidor final protegido")
    users = db.scalars(select(User)).all()
    if len(users) > 1 or any(user.role != "admin" or not user.is_active for user in users):
        raise ValueError("Solo se permite un administrador inicial activo; revise los usuarios existentes")
    if users and users[0].username in {username for username, _ in CASHIERS}:
        raise ValueError("El usuario del administrador coincide con un cajero de demostración")
    sequence = db.get(InvoiceSequence, 1)
    if sequence is None or sequence.last_number != 0:
        raise ValueError("La secuencia de facturas no está en su estado inicial")
    return {"completed": False, "admin_id": users[0].id if users else None, "final_id": customers[0].id}


def _invoice_dates(now, rng):
    local = now.astimezone(invoices.DOMINICAN_TIME)
    today = local.date()
    days = ([0] * 10 + [1] * 8 + [rng.randint(2, 6) for _ in range(22)]
            + [rng.randint(7, 29) for _ in range(50)] + [rng.randint(30, 89) for _ in range(160)]
            + [rng.randint(90, 330) for _ in range(342)])
    for months_ago in range(4, 12):
        month_index = today.year * 12 + today.month - 1 - months_ago
        year, month_zero = divmod(month_index, 12)
        historical = date(year, month_zero + 1, min(today.day, calendar.monthrange(year, month_zero + 1)[1]))
        days.append((today - historical).days)
    result = []
    for offset in days:
        day = today - timedelta(days=offset)
        end = local if offset == 0 else datetime.combine(day, time(23, 59, 59), invoices.DOMINICAN_TIME)
        start = datetime.combine(day, time.min, invoices.DOMINICAN_TIME)
        second = rng.randrange(int((end - start).total_seconds()) + 1)
        result.append((start + timedelta(seconds=second)).astimezone(timezone.utc))
    return sorted(result)


def seed(db, password_hashes, *, now=None, progress=print, fail_after=None):
    """Generate data in one transaction; exceptions roll back every change.

    Password hashes are provided by the interactive CLI, not persisted in source.
    ``fail_after`` is an internal test hook; it is not exposed by the CLI or API.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now > datetime.now(timezone.utc):
        raise ValueError("La fecha de referencia debe tener zona horaria y no estar en el futuro")
    rng = Random(SEED)
    dates = _invoice_dates(now, rng)
    beginning = dates[0] - timedelta(days=2)
    utc_beginning = beginning.astimezone(timezone.utc).replace(tzinfo=None)
    with managed_transaction(db):
        state = preflight(db)
        if state["completed"]:
            progress("Esta versión del seeder ya se ejecutó; no se realizaron cambios.")
            return {"already_seeded": True}
        required = {username for username, _ in CASHIERS}
        if state["admin_id"] is None:
            required.add("demo.admin")
        if set(password_hashes) != required or not all(password_hashes.values()):
            raise ValueError("Faltan credenciales iniciales para los usuarios nuevos")
        if state["admin_id"] is None:
            admin = User(username="demo.admin", full_name="Administrador de demostración", role="admin",
                         password_hash=password_hashes["demo.admin"], created_at=utc_beginning, updated_at=utc_beginning)
            db.add(admin)
            db.flush()
        else:
            admin = db.get(User, state["admin_id"])
        admin_id = admin.id
        cashiers = []
        for username, name in CASHIERS:
            user = User(username=username, full_name=name, role="cashier", password_hash=password_hashes[username],
                        created_at=utc_beginning, updated_at=utc_beginning)
            db.add(user)
            db.flush()
            cashiers.append(user.id)
        progress("Usuarios creados; preparando categorías y productos...")
        product_ids = []
        for category_index, (name, products) in enumerate(CATALOG.items()):
            category_data = catalog.save_category(db, db.get(User, admin_id), {"name": name, "description": "Categoría de demostración"})
            category = db.get(Category, category_data["id"])
            category.created_at = category.updated_at = utc_beginning
            db.flush()
            for product_index, (product_name, price) in enumerate(products):
                number = len(product_ids)
                # Explicitly demonstration rates supported by the application, not tax advice.
                tax = Decimal("0") if category_index in (1, 2) else Decimal("18")
                data = {"category_id": category.id, "code": f"DEMO-{number + 1:03d}", "name": product_name,
                        "description": f"{product_name} para minimarket de demostración", "purchase_price": price * (60 + 5 * (number % 5)),
                        "sale_price": price * 100, "tax_rate": tax, "initial_stock": Decimal("100"),
                        "minimum_stock": Decimal("10")}
                item = catalog.create_product(db, db.get(User, admin_id), data, created_at=beginning)
                product_ids.append(item["id"])
                catalog.adjust_stock(db, db.get(User, admin_id), item["id"], "entry", Decimal("50"),
                                     "Reposición de mercancía", occurred_at=beginning + timedelta(hours=1))
        inactive_category = catalog.save_category(db, db.get(User, admin_id), {"name": "Productos descontinuados"})
        category = db.get(Category, inactive_category["id"])
        category.created_at = category.updated_at = utc_beginning
        db.flush()
        catalog.category_active(db, db.get(User, admin_id), category.id, False)
        customers = []
        for index in range(50):
            customer = Customer(name=f"{FIRST_NAMES[index % 10]} {LAST_NAMES[index // 10]}",
                                phone=f"809555{100 + index:04d}", email=f"cliente{index + 1:02d}@example.com",
                                address=f"Calle ficticia {index + 1}, Santo Domingo", is_active=index < 45,
                                created_at=utc_beginning, updated_at=utc_beginning)
            db.add(customer)
            db.flush()
            customers.append(customer.id)
        db.flush()
        progress("Generando 600 facturas y movimientos de inventario...")
        methods = ["cash"] * 330 + ["card"] * 180 + ["transfer"] * 90
        rng.shuffle(methods)
        for index, issued_at in enumerate(dates):
            # Popular items appear more frequently while every product retains sales history.
            count = 1 + index % 7
            chosen = {product_ids[index % len(product_ids)]}
            while len(chosen) < count:
                chosen.add(product_ids[int(rng.random() ** 1.6 * len(product_ids))])
            rows = [{"product_id": product_id, "quantity": str(rng.randint(1, 4)),
                     "discount": 100 if (index + product_id) % 5 == 0 else 0} for product_id in sorted(chosen)]
            for row in rows:
                if db.get(Product, row["product_id"]).stock < Decimal(row["quantity"]):
                    catalog.adjust_stock(db, db.get(User, admin_id), row["product_id"], "entry", Decimal("100"),
                                         "Reposición de mercancía", occurred_at=issued_at)
            customer_id = state["final_id"] if index % 4 == 0 else customers[rng.randrange(8) if index % 3 else rng.randrange(8, 35)]
            cashier = db.get(User, cashiers[index % len(cashiers)])
            request = PreviewRequest(customer_id=customer_id, items=rows)
            quote = invoices.preview(db, cashier, request)
            method = methods[index]
            received = quote["total"] + (5000 if index % 2 else 0) if method == "cash" else None
            body = InvoiceCreate(customer_id=customer_id, items=rows, quote=quote["quote"],
                                 payment_method=method, payment_received=received)
            issued = invoices.emit(db, cashier, body, f"{VERSION}-invoice-{index:04d}", issued_at=issued_at)
            if index % 20 == 0:
                cancellation.cancel_invoice(db, db.get(User, admin_id), issued["id"], REASONS[(index // 20) % len(REASONS)],
                                            cancelled_at=issued_at)
            if fail_after is not None and index + 1 == fail_after:
                raise RuntimeError("Fallo de prueba durante la generación")
            if (index + 1) % 100 == 0:
                progress(f"Facturas procesadas: {index + 1}/600")
        for index, product_id in enumerate(product_ids):
            target = Decimal(40 + index % 50) if index < 60 else Decimal(1 + index % 9) if index < 70 else Decimal("0") if index < 75 else Decimal("20")
            catalog.adjust_stock(db, db.get(User, admin_id), product_id, "correction", target,
                                 "Conteo de inventario de demostración", occurred_at=now)
            if index >= 75:
                catalog.product_active(db, db.get(User, admin_id), product_id, False)
        last_cashier = db.get(User, cashiers[-1])
        last_cashier.is_active = False
        last_cashier.session_version += 1
        db.flush()
        counts = {"admins": db.scalar(select(func.count()).select_from(User).where(User.role == "admin")),
                  "cashiers": db.scalar(select(func.count()).select_from(User).where(User.role == "cashier")),
                  "categories": db.scalar(select(func.count()).select_from(Category)),
                  "products": db.scalar(select(func.count()).select_from(Product)),
                  "customers": db.scalar(select(func.count()).select_from(Customer)) - 1,
                  "invoices": db.scalar(select(func.count()).select_from(Invoice)),
                  "issued": db.scalar(select(func.count()).select_from(Invoice).where(Invoice.status == "issued")),
                  "cancelled": db.scalar(select(func.count()).select_from(Invoice).where(Invoice.status == "cancelled")),
                  "details": db.scalar(select(func.count()).select_from(InvoiceDetail)),
                  "movements": db.scalar(select(func.count()).select_from(InventoryMovement))}
        if (counts["admins"], counts["cashiers"], counts["categories"], counts["products"], counts["customers"], counts["invoices"], counts["issued"], counts["cancelled"]) != (1, 5, 9, 80, 50, 600, 570, 30) or counts["details"] < 1500 or counts["movements"] < 1500:
            raise RuntimeError("Los totales generados no cumplen los requisitos")
        db.execute(text("INSERT INTO seed_versions (version) VALUES (:version)"), {"version": VERSION})
        progress("Generación terminada; confirmando la transacción...")
        return counts


def _password(label):
    value = getpass(f"Contraseña inicial para {label} (12 a 1024 caracteres): ")
    confirmation = getpass(f"Confirme la contraseña para {label}: ")
    if not 12 <= len(value) <= 1024 or value != confirmation:
        raise ValueError("Contraseña inválida o confirmación diferente")
    return hasher.hash(value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Comprueba los requisitos sin escribir ni pedir contraseñas")
    args = parser.parse_args()
    url = make_url(DATABASE_URL)
    if url.drivername != "sqlite" or not url.database or url.database == ":memory:" or url.query or not Path(url.database).is_file():
        raise SystemExit("DATABASE_URL debe apuntar a un archivo SQLite existente y migrado")
    try:
        with SessionLocal() as db:
            state = preflight(db)
        if state["completed"]:
            print("Esta versión del seeder ya se ejecutó; no se realizaron cambios.")
            return
        secret()  # The existing invoice preview service requires JWT_SECRET.
        print("Plan: 1 administrador, 5 cajeros, 9 categorías, 80 productos, 50 clientes y 600 facturas (30 anuladas).")
        if args.dry_run:
            print("Dry-run: requisitos comprobados; no se escribió en la base.")
            return
        if not sys.stdin.isatty() or not sys.stderr.isatty():
            raise ValueError("La ejecución requiere una terminal interactiva para introducir las contraseñas sin eco")
        if input("Escriba SEMBRAR para confirmar la creación de datos ficticios: ").strip() != "SEMBRAR":
            print("Operación cancelada; no se realizaron cambios.")
            return
        hashes = {username: _password(name) for username, name in CASHIERS}
        if state["admin_id"] is None:
            hashes["demo.admin"] = _password("demo.admin")
        with SessionLocal() as db:
            result = seed(db, hashes)
        print("Resumen:", result)
    except (ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
