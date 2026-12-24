import os
from contextlib import closing
import sqlite3
import subprocess
import sys

import pytest
from sqlalchemy import func, select

from app.models import Category, Customer, InventoryMovement, Product, User
from app.seed_demo import seed
from app.sqlite_backup import backup, restore, verify
from test_catalog import create_category, create_product
from test_customers import authenticate, client
from test_invoices import quote, sale


def test_demo_seed_is_idempotent_and_preserves_initial_movements(client):
    _, sessions = client
    with sessions() as db:
        seed(db, "admin")
        seed(db, "admin")
        assert db.scalar(select(func.count(Product.id))) == 3
        assert db.scalar(select(func.count(Category.id))) == 2
        assert db.scalar(select(func.count(Customer.id)).where(Customer.is_final_consumer.is_(False))) == 3
        for product in db.scalars(select(Product)):
            movement = db.scalar(select(InventoryMovement).where(InventoryMovement.product_id == product.id))
            assert movement.movement_type == "initial" and movement.resulting_stock == product.stock
    with sessions() as db:
        db.add(Category(name="Real", name_key="real"))
        db.commit()
        with pytest.raises(ValueError, match="ajenos"):
            seed(db, "admin")


def test_backup_restore_and_migrate_copy(client, tmp_path):
    _, sessions = client
    source = sessions.kw["bind"].url.database
    copy = tmp_path / "backup.db"
    backup(source, copy)
    verify(copy)
    with pytest.raises(FileExistsError):
        backup(source, copy)
    destination = tmp_path / "restore.db"
    with closing(sqlite3.connect(destination)) as db:
        db.execute("CREATE TABLE original (x INTEGER)")
        db.commit()
    with pytest.raises(ValueError):
        restore(copy, destination, False, True)
    with closing(sqlite3.connect(destination)) as db:
        assert db.execute("SELECT name FROM sqlite_master WHERE name='original'").fetchone()
    restore(copy, destination, True, True)
    verify(destination)
    env = {**os.environ, "DATABASE_URL": "sqlite:///" + destination.as_posix()}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True, capture_output=True)
    with closing(sqlite3.connect(destination)) as db:
        assert db.execute("SELECT count(*) FROM users").fetchone()[0] == 2
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    with pytest.raises(ValueError):
        restore(copy, destination, True, False)
    copy.write_bytes(b"invalid")
    with pytest.raises(sqlite3.DatabaseError):
        verify(copy)


def test_complete_business_flow_and_cashier_restrictions(client):
    http, _ = client
    admin = authenticate(http, "admin")
    cashier = http.post("/api/users", headers=admin, json={"username": "newcashier", "full_name": "Cajero de prueba", "role": "cashier", "password": "contraseña segura 123"})
    assert cashier.status_code == 201, cashier.text
    customer = http.post("/api/customers", headers=admin, json={"name": "Cliente de prueba"}).json()
    category = create_category(http, admin)
    product = create_product(http, admin, category, initial_stock="0")
    product_id = product["id"]
    adjustment = http.post(f"/api/products/{product_id}/stock-adjustments", headers=admin, json={"movement_type": "entry", "quantity": "10", "reason": "Entrada inicial"})
    assert adjustment.status_code == 201
    items = [{"product_id": product_id, "quantity": "2", "discount": 0}]
    preview = quote(http, admin, customer["id"], items)
    result = sale(http, admin, customer["id"], items, preview["quote"], key="integration-sale-001", payment_received=10000)
    assert result.status_code == 201
    invoice = result.json()
    assert http.get(f"/api/invoices/{invoice['id']}/pdf").content.startswith(b"%PDF")
    assert http.get("/api/invoices").json()["total"] == 1
    assert float(http.get(f"/api/products/{product_id}").json()["stock"]) == 8
    assert http.get("/api/dashboard").json()["summary"]["total"] == invoice["total"]
    assert http.get("/api/reports/summary").json()["total"] == invoice["total"]
    assert http.get("/api/reports/export", params={"kind": "sales", "format": "csv"}).status_code == 200
    assert http.post(f"/api/invoices/{invoice['id']}/cancel", headers=admin, json={"reason": "Prueba"}).status_code == 200
    assert float(http.get(f"/api/products/{product_id}").json()["stock"]) == 10
    summary = http.get("/api/dashboard").json()["summary"]
    assert summary["total"] == 0 and summary["cancelled_count"] == 1
    assert http.post("/api/auth/logout", headers=admin).status_code == 204
    assert http.get("/api/auth/me").status_code == 401
    cashier_headers = authenticate(http, "newcashier")
    assert http.get(f"/api/invoices/{invoice['id']}").status_code == 403
    assert http.get("/api/reports/summary").status_code == 403
    assert http.post(f"/api/invoices/{invoice['id']}/cancel", headers=cashier_headers, json={"reason": "No permitido"}).status_code == 403
    assert http.get("/api/dashboard").json()["summary"]["total"] == 0
    assert http.post("/api/auth/logout", headers=cashier_headers).status_code == 204
