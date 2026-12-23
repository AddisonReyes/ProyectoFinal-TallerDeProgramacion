from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest
import jwt
from fastapi import HTTPException
from pypdf import PdfReader
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from test_customers import authenticate, client
from test_catalog import create_category, create_product
from app.models import User
from app.schemas.invoice import InvoiceCreate, PreviewRequest
from app.services.invoices import emit, preview
from app.core.security import secret


def quote(http, headers, customer_id, items):
    response = http.post("/api/invoices/preview", headers=headers, json={"customer_id": customer_id, "items": items})
    assert response.status_code == 200, response.text
    return response.json()


def sale(http, headers, customer_id, items, quote_token, key="sale-key-00000001", **payment):
    return http.post("/api/invoices", headers={**headers, "Idempotency-Key": key}, json={"customer_id": customer_id, "items": items,
                     "quote": quote_token, "payment_method": payment.get("payment_method", "cash"), "payment_received": payment.get("payment_received", 4000)})


def test_sale_math_snapshots_idempotency_and_pdf(client):
    http, sessions = client
    headers = authenticate(http, "admin")
    category = create_category(http, headers)
    first = create_product(http, headers, category)
    second = create_product(http, headers, category, code="EX", name="Exento", sale_price=500, tax_rate="0")
    items = [{"product_id": first["id"], "quantity": "1", "discount": 50}, {"product_id": first["id"], "quantity": "1", "discount": 50},
             {"product_id": second["id"], "quantity": "1.5", "discount": 0}]
    result = quote(http, headers, 1, items)
    assert (result["subtotal"], result["discount"], result["tax_amount"], result["total"]) == (2850, 100, 360, 3110)
    assert len(result["lines"]) == 2
    response = sale(http, headers, 1, items, result["quote"])
    assert response.status_code == 201, response.text
    invoice = response.json()
    assert invoice["invoice_number"] == "FAC-000001" and invoice["change_due"] == 890
    assert invoice["customer_name"] == "Consumidor final" and invoice["cashier_name"] == "Admin"
    assert Decimal(http.get(f"/api/products/{first['id']}").json()["stock"]) == 8
    history = http.get(f"/api/products/{first['id']}/stock-movements").json()
    assert history["total"] == 2
    with sessions() as db:
        assert db.execute(text("SELECT invoice_id FROM inventory_movements WHERE movement_type='exit'")).first()[0] == invoice["id"]
        assert db.execute(text("SELECT typeof(total), total FROM invoices WHERE id=:id"), {"id": invoice["id"]}).one() == ("integer", 3110)
    repeat = sale(http, headers, 1, items, "expired-or-invalid-but-retry", payment_received=4000)
    assert repeat.status_code == 201 and repeat.json()["id"] == invoice["id"]
    assert sale(http, headers, 1, items, result["quote"], payment_received=5000).status_code == 409
    assert Decimal(http.get(f"/api/products/{first['id']}").json()["stock"]) == 8
    assert http.patch(f"/api/products/{first['id']}", headers=headers, json={"name": "Nombre nuevo", "sale_price": 2222, "tax_rate": "0"}).status_code == 200
    with sessions() as db:
        db.execute(text("UPDATE users SET full_name='Nombre cambiado' WHERE id=1"))
        db.commit()
    receipt = http.get(f"/api/invoices/{invoice['id']}/pdf")
    assert receipt.status_code == 200 and receipt.content.startswith(b"%PDF")
    pdf_text = " ".join(page.extract_text() for page in PdfReader(BytesIO(receipt.content)).pages)
    assert "Producto" in pdf_text and "Nombre nuevo" not in pdf_text and "Admin" in pdf_text and "NO FISCAL" in pdf_text
    assert "RD$ 10.50" in pdf_text and "RD$ 31.10" in pdf_text
    assert http.get(f"/api/invoices/{invoice['id']}").json()["lines"][0]["unit_price"] == 1050


def test_validation_price_change_payments_and_permissions(client):
    http, sessions = client
    assert http.get("/api/invoices/1").status_code == 401
    admin = authenticate(http, "admin")
    product = create_product(http, admin, create_category(http, admin))
    item = [{"product_id": product["id"], "quantity": "1", "discount": 0}]
    assert http.post("/api/invoices/preview", headers=admin, json={"customer_id": 1, "items": [{**item[0], "unit_price": 1}]}).status_code == 422
    assert http.post("/api/invoices/preview", headers=admin, json={"customer_id": 1, "items": []}).status_code == 422
    for quantity in ("0", "-1", "11"):
        status = http.post("/api/invoices/preview", headers=admin, json={"customer_id": 1, "items": [{"product_id": product["id"], "quantity": quantity}]}).status_code
        assert status == (400 if quantity == "11" else 422)
    assert http.post("/api/invoices/preview", headers=admin, json={"customer_id": 1, "items": [{"product_id": product["id"], "quantity": "1", "discount": 1051}]}).status_code == 400
    assert http.post("/api/invoices/preview", headers=admin, json={"customer_id": 1, "items": [{"product_id": product["id"], "quantity": "1", "discount": 1051}, {"product_id": product["id"], "quantity": "1", "discount": 0}]}).status_code == 400
    q = quote(http, admin, 1, item)
    assert sale(http, admin, 1, item, q["quote"], payment_received=1).status_code == 400
    assert http.patch(f"/api/products/{product['id']}", headers=admin, json={"sale_price": 1200}).status_code == 200
    assert sale(http, admin, 1, item, q["quote"]).status_code == 409
    assert http.patch(f"/api/products/{product['id']}", headers=admin, json={"sale_price": 1050}).status_code == 200
    assert sale(http, admin, 1, item, q["quote"]).status_code == 409
    assert http.patch(f"/api/products/{product['id']}", headers=admin, json={"sale_price": 1200}).status_code == 200
    q2 = quote(http, admin, 1, item)
    result = sale(http, admin, 1, item, q2["quote"], payment_method="card", payment_received=None)
    assert result.status_code == 201 and result.json()["payment_received"] is None
    assert http.post("/api/invoices/preview", json={"customer_id": 1, "items": item}).status_code == 403
    cashier = authenticate(http, "cashier")
    assert http.get(f"/api/invoices/{result.json()['id']}").status_code == 403
    assert http.get(f"/api/invoices/{result.json()['id']}/pdf").status_code == 403
    q3 = quote(http, cashier, 1, item)
    second = sale(http, cashier, 1, item, q3["quote"], key="sale-key-00000002", payment_method="transfer", payment_received=None)
    assert second.status_code == 201 and second.json()["invoice_number"] == "FAC-000002"
    assert http.get(f"/api/invoices/{second.json()['id']}/pdf").status_code == 200
    admin = authenticate(http, "admin")
    assert http.get(f"/api/invoices/{second.json()['id']}").status_code == 200
    assert http.delete(f"/api/products/{product['id']}", headers=admin).status_code == 200
    cashier = authenticate(http, "cashier")
    assert http.post("/api/invoices/preview", headers=cashier, json={"customer_id": 1, "items": item}).status_code == 400
    with sessions() as db:
        db.execute(text("INSERT INTO customers (id, name, is_active) VALUES (100, 'Inactivo', 0)"))
        db.commit()
    assert http.post("/api/invoices/preview", headers=cashier, json={"customer_id": 100, "items": item}).status_code == 400


def test_rollback_and_concurrent_sales(client):
    http, sessions = client
    headers = authenticate(http, "admin")
    product = create_product(http, headers, create_category(http, headers))
    item = [{"product_id": product["id"], "quantity": "7", "discount": 0}]
    q = quote(http, headers, 1, item)
    with sessions() as db:
        db.execute(text("CREATE TRIGGER fail_sale BEFORE INSERT ON inventory_movements WHEN NEW.invoice_id IS NOT NULL BEGIN SELECT RAISE(ABORT, 'test'); END"))
        db.commit()
    with pytest.raises(IntegrityError):
        sale(http, headers, 1, item, q["quote"], payment_received=10000)
    with sessions() as db:
        assert db.execute(text("SELECT count(*) FROM invoices")).scalar_one() == 0
        assert db.execute(text("SELECT last_number FROM invoice_sequence")).scalar_one() == 0
        assert Decimal(str(db.execute(text("SELECT stock FROM products WHERE id=:id"), {"id": product['id']}).scalar_one())) == 10
        db.execute(text("DROP TRIGGER fail_sale"))
        db.commit()
    def attempt(index):
        with sessions() as db:
            user = db.get(User, 1)
            data = PreviewRequest(customer_id=1, items=item)
            try:
                token = preview(db, user, data)["quote"]
                body = InvoiceCreate(customer_id=1, items=item, quote=token, payment_method="cash", payment_received=10000)
                return emit(db, user, body, f"concurrent-key-{index:08d}")["invoice_number"]
            except HTTPException as exc:
                return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, range(2)))
    assert results.count("FAC-000001") == 1 and results.count(400) == 1
    with sessions() as db:
        assert db.execute(text("SELECT count(*) FROM invoices")).scalar_one() == 1
        assert Decimal(str(db.execute(text("SELECT stock FROM products WHERE id=:id"), {"id": product['id']}).scalar_one())) == 3


def test_rounding_expiration_and_same_key_concurrency(client):
    http, sessions = client
    headers = authenticate(http, "admin")
    product = create_product(http, headers, create_category(http, headers), sale_price=1, tax_rate="50")
    items = [{"product_id": product["id"], "quantity": "0.5", "discount": 0}]
    q = quote(http, headers, 1, items)
    assert (q["subtotal"], q["tax_amount"], q["total"]) == (1, 1, 2)
    expired = jwt.encode({"sub": "1", "type": "sale_quote", "fingerprint": "x", "prices": [],
                          "iat": datetime.now(timezone.utc) - timedelta(hours=2), "exp": datetime.now(timezone.utc) - timedelta(hours=1)}, secret(), algorithm="HS256")
    assert sale(http, headers, 1, items, expired, key="expired-key-000001").status_code == 409
    def same_sale(_):
        with sessions() as db:
            user = db.get(User, 1)
            body = InvoiceCreate(customer_id=1, items=items, quote=q["quote"], payment_method="cash", payment_received=4000)
            return emit(db, user, body, "same-sale-key-0001")["id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(same_sale, range(2)))
    assert results[0] == results[1]
    with sessions() as db:
        assert db.execute(text("SELECT count(*) FROM invoices")).scalar_one() == 1
        assert Decimal(str(db.execute(text("SELECT stock FROM products WHERE id=:id"), {"id": product["id"]}).scalar_one())) == Decimal("9.5")


def test_concurrent_sales_receive_distinct_consecutive_numbers(client):
    http, sessions = client
    headers = authenticate(http, "admin")
    product = create_product(http, headers, create_category(http, headers))
    items = [{"product_id": product["id"], "quantity": "1", "discount": 0}]
    q = quote(http, headers, 1, items)
    def make_sale(index):
        with sessions() as db:
            user = db.get(User, 1)
            body = InvoiceCreate(customer_id=1, items=items, quote=q["quote"], payment_method="cash", payment_received=4000)
            return emit(db, user, body, f"different-key-{index:08d}")["invoice_number"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        numbers = list(pool.map(make_sale, range(2)))
    assert sorted(numbers) == ["FAC-000001", "FAC-000002"]
    with sessions() as db:
        assert db.execute(text("SELECT count(*) FROM inventory_movements WHERE invoice_id IS NOT NULL")).scalar_one() == 2
        assert Decimal(str(db.execute(text("SELECT stock FROM products WHERE id=:id"), {"id": product["id"]}).scalar_one())) == 8


def test_migration_rejects_noncent_legacy_invoice_before_changes(tmp_path):
    path = tmp_path / "legacy_invoice.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{path.as_posix()}"}
    backend = Path(__file__).resolve().parents[1]
    def migrate(revision, check=True):
        return subprocess.run([sys.executable, "-m", "alembic", "upgrade", revision], cwd=backend, env=env, capture_output=True, text=True, check=check)
    migrate("20261223_04")
    db = sqlite3.connect(path)
    db.execute("INSERT INTO users (id, username, password_hash, full_name, role) VALUES (1, 'a', 'h', 'A', 'admin')")
    db.execute("INSERT INTO invoices (invoice_number, customer_id, user_id, subtotal, tax_amount, total, payment_method) VALUES ('OLD', 1, 1, 10.123, 0, 10.123, 'cash')")
    db.commit()
    result = migrate("head", check=False)
    assert result.returncode != 0 and "Importe incompatible" in result.stderr
    assert db.execute("SELECT total FROM invoices").fetchone()[0] == 10.123
    assert "idempotency_key" not in [column[1] for column in db.execute("PRAGMA table_info(invoices)")]
    db.close()


def test_customer_contact_snapshot_is_used_in_pdf(client):
    http, _ = client
    headers = authenticate(http, "admin")
    customer = http.post("/api/customers", headers=headers, json={"name": "Cliente Original", "phone": "8091111111", "email": "original@example.com", "address": "Calle Antigua"}).json()
    product = create_product(http, headers, create_category(http, headers))
    items = [{"product_id": product["id"], "quantity": "1", "discount": 0}]
    preview_result = quote(http, headers, customer["id"], items)
    invoice = sale(http, headers, customer["id"], items, preview_result["quote"]).json()
    assert http.patch(f"/api/customers/{customer['id']}", headers=headers, json={"name": "Cliente Nuevo", "phone": "8292222222", "email": "nuevo@example.com", "address": "Calle Nueva"}).status_code == 200
    pdf = http.get(f"/api/invoices/{invoice['id']}/pdf")
    contents = " ".join(page.extract_text() for page in PdfReader(BytesIO(pdf.content)).pages)
    assert "Cliente Original" in contents and "8091111111" in contents and "original@example.com" in contents and "Calle Antigua" in contents
    assert "Cliente Nuevo" not in contents and "Calle Nueva" not in contents
