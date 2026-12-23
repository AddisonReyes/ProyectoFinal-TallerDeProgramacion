import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from test_customers import authenticate, client  # shared isolated migrated database fixture
from app.models import User
from app.services.catalog import adjust_stock

BACKEND = Path(__file__).resolve().parents[1]


def create_category(http, headers, name="Bebidas"):
    result = http.post("/api/categories", headers=headers, json={"name": name})
    assert result.status_code == 201, result.text
    return result.json()["id"]


def create_product(http, headers, category_id, **values):
    body = {"category_id": category_id, "code": "P1", "name": "Producto", "purchase_price": 500, "sale_price": 1050,
            "initial_stock": "10.000", "minimum_stock": "3", "tax_rate": "18"}
    result = http.post("/api/products", headers=headers, json={**body, **values})
    assert result.status_code == 201, result.text
    return result.json()


def test_category_and_product_permissions_and_crud(client):
    http, sessions = client
    assert http.get("/api/products").status_code == 401
    headers = authenticate(http, "admin")
    category_id = create_category(http, headers, "  Café  ")
    assert http.post("/api/categories", headers=headers, json={"name": "café"}).status_code == 409
    assert http.patch(f"/api/categories/{category_id}", headers=headers, json={"description": "General"}).status_code == 200
    item = create_product(http, headers, category_id)
    product_id = item["id"]
    assert item["sale_price"] == 1050 and item["purchase_price"] == 500
    assert http.get(f"/api/categories/{category_id}").json()["product_count"] == 1
    assert http.delete(f"/api/categories/{category_id}", headers=headers).status_code == 400
    assert http.patch(f"/api/products/{product_id}", headers=headers, json={"stock": "0"}).status_code == 422
    assert http.patch(f"/api/products/{product_id}", headers=headers, json={"sale_price": 999}).json()["sale_price"] == 999
    assert http.post("/api/products", headers=headers, json={"code": "P1", "name": "Duplicado", "category_id": category_id, "sale_price": 0}).status_code == 409
    assert http.delete(f"/api/products/{product_id}", headers=headers).status_code == 200
    assert http.delete(f"/api/categories/{category_id}", headers=headers).status_code == 200
    assert http.patch(f"/api/products/{product_id}/activate", headers=headers).status_code == 400
    assert http.post("/api/products", headers=headers, json={"code": "P2", "name": "Otro", "category_id": category_id, "sale_price": 0}).status_code == 400
    assert http.patch(f"/api/categories/{category_id}/activate", headers=headers).status_code == 200
    assert http.patch(f"/api/products/{product_id}/activate", headers=headers).status_code == 200
    cashier = authenticate(http, "cashier")
    assert "purchase_price" not in http.get(f"/api/products/{product_id}").json()
    assert "purchase_price" not in http.get("/api/products").json()["items"][0]
    assert http.get("/api/categories").status_code == 200
    assert http.post("/api/categories", headers=cashier, json={"name": "No"}).status_code == 403
    assert http.post(f"/api/products/{product_id}/stock-adjustments", headers=cashier, json={"movement_type": "entry", "quantity": 1, "reason": "x"}).status_code == 403
    assert http.get(f"/api/products/{product_id}/stock-movements").status_code == 403
    with sessions() as db:
        assert db.execute(text("SELECT typeof(sale_price) FROM products WHERE id=:id"), {"id": product_id}).scalar_one() == "integer"


def test_validation_adjustment_history_and_filters(client):
    http, sessions = client
    headers = authenticate(http, "admin")
    category_id = create_category(http, headers)
    for body in ({"code": "X", "name": "X", "category_id": category_id, "sale_price": -1},
                 {"code": "X", "name": "X", "category_id": category_id, "sale_price": 100, "initial_stock": "-1"},
                 {"code": "X", "name": "X", "category_id": category_id, "sale_price": 100, "tax_rate": "101"},
                 {"code": "X", "name": "X", "category_id": category_id, "sale_price": 1.2}):
        assert http.post("/api/products", headers=headers, json=body).status_code == 422
    item = create_product(http, headers, category_id)
    product_id = item["id"]
    assert item["availability"] == "available"
    base = f"/api/products/{product_id}"
    assert http.post(base + "/stock-adjustments", headers=headers, json={"movement_type": "exit", "quantity": "11", "reason": "Pérdida"}).status_code == 400
    assert http.post(base + "/stock-adjustments", headers=headers, json={"movement_type": "entry", "quantity": "1", "reason": " "}).status_code == 422
    result = http.post(base + "/stock-adjustments", headers=headers, json={"movement_type": "exit", "quantity": "7.5", "reason": "Salida"})
    assert result.status_code == 201 and Decimal(result.json()["resulting_stock"]) == Decimal("2.5")
    assert http.get(base).json()["availability"] == "low_stock"
    assert http.get("/api/products", params={"availability": "low_stock", "search": "P1", "category_id": category_id}).json()["total"] == 1
    assert http.post(base + "/stock-adjustments", headers=headers, json={"movement_type": "correction", "quantity": "0", "reason": "Conteo"}).status_code == 201
    assert http.get(base).json()["availability"] == "out_of_stock"
    assert http.post(base + "/stock-adjustments", headers=headers, json={"movement_type": "entry", "quantity": "2", "reason": "Compra"}).status_code == 201
    assert http.get(base + "/stock-movements", params={"page_size": 2}).json()["total"] == 4
    assert http.get("/api/products", params={"sort": "price", "order": "desc", "page_size": 1, "low_stock": True}).json()["total"] == 1
    with sessions() as db:
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE inventory_movements SET reason='cambio' WHERE product_id=:id"), {"id": product_id})


def test_atomicity_and_concurrent_withdrawals(client):
    http, sessions = client
    headers = authenticate(http, "admin")
    product_id = create_product(http, headers, create_category(http, headers))["id"]
    with sessions() as db:
        db.execute(text("CREATE TRIGGER test_abort_movement BEFORE INSERT ON inventory_movements WHEN NEW.reason = 'fail' BEGIN SELECT RAISE(ABORT, 'test'); END"))
        db.commit()
    with pytest.raises(IntegrityError):
        http.post(f"/api/products/{product_id}/stock-adjustments", headers=headers, json={"movement_type": "entry", "quantity": "1", "reason": "fail"})
    assert Decimal(http.get(f"/api/products/{product_id}").json()["stock"]) == Decimal("10")
    def withdraw(_):
        with sessions() as db:
            try:
                adjust_stock(db, db.get(User, 1), product_id, "exit", Decimal("7"), "Concurrente")
                return "ok"
            except HTTPException as exc:
                return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(withdraw, range(2)))
    assert results.count("ok") == 1 and results.count(400) == 1
    assert Decimal(http.get(f"/api/products/{product_id}").json()["stock"]) == Decimal("3")
    assert http.get(f"/api/products/{product_id}/stock-movements").json()["total"] == 2


def test_legacy_prices_and_invoice_history(tmp_path):
    path = tmp_path / "legacy.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{path.as_posix()}"}
    def migrate(revision, check=True):
        return subprocess.run([sys.executable, "-m", "alembic", "upgrade", revision], cwd=BACKEND, env=env, capture_output=True, text=True, check=check)
    migrate("20261223_03")
    db = sqlite3.connect(path)
    db.execute("INSERT INTO users (id, username, password_hash, full_name, role) VALUES (1, 'a', 'h', 'A', 'admin')")
    db.execute("INSERT INTO categories (id, name) VALUES (1, 'Bebidas')")
    db.execute("INSERT INTO products (id, category_id, code, name, purchase_price, sale_price) VALUES (1, 1, 'P', 'P', 5.50, 10.25)")
    db.execute("INSERT INTO invoices (id, invoice_number, customer_id, user_id, subtotal, tax_amount, total, payment_method) VALUES (1, 'FAC-000007', 1, 1, 10.25, 0, 10.25, 'cash')")
    db.execute("INSERT INTO invoice_details (invoice_id, product_id, product_name, quantity, unit_price, tax_rate, tax_amount, total) VALUES (1, 1, 'P', 1, 10.25, 0, 0, 10.25)")
    db.commit()
    migrate("head")
    assert db.execute("SELECT purchase_price, sale_price FROM products").fetchone() == (550, 1025)
    assert db.execute("SELECT unit_price FROM invoice_details").fetchone()[0] == 1025
    assert db.execute("SELECT name_key FROM categories").fetchone()[0] == "bebidas"
    assert db.execute("SELECT total, customer_name, cashier_name FROM invoices").fetchone() == (1025, "Consumidor final", "A")
    assert db.execute("SELECT last_number FROM invoice_sequence").fetchone()[0] == 7
    db.close()


def test_migration_rejects_ambiguous_legacy_data_before_changes(tmp_path):
    path = tmp_path / "ambiguous.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{path.as_posix()}"}
    def migrate(revision, check=True):
        return subprocess.run([sys.executable, "-m", "alembic", "upgrade", revision], cwd=BACKEND, env=env, capture_output=True, text=True, check=check)
    migrate("20261223_03")
    db = sqlite3.connect(path)
    db.execute("INSERT INTO categories (id, name) VALUES (1, 'Café'), (2, 'CAFÉ')")
    db.execute("INSERT INTO products (category_id, code, name, purchase_price, sale_price) VALUES (1, 'P', 'P', 1, 10.123)")
    db.commit()
    result = migrate("head", check=False)
    assert result.returncode != 0 and "categoría" in result.stderr
    assert "name_key" not in [column[1] for column in db.execute("PRAGMA table_info(categories)")]
    db.execute("UPDATE categories SET name = 'Otras' WHERE id = 2")
    db.commit()
    result = migrate("head", check=False)
    assert result.returncode != 0 and "Precio incompatible" in result.stderr
    assert db.execute("SELECT sale_price FROM products").fetchone()[0] == 10.123
    assert "name_key" not in [column[1] for column in db.execute("PRAGMA table_info(categories)")]
    db.close()
