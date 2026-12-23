from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from io import BytesIO

import pytest
from fastapi import HTTPException
from pypdf import PdfReader
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from test_customers import authenticate, client
from test_catalog import create_category, create_product
from test_invoices import quote, sale
from app.models import User
from app.services.cancellation import cancel_invoice


def make_invoice(http, headers, product_id, key="history-sale-00001", customer_id=1, quantity="2"):
    items = [{"product_id": product_id, "quantity": quantity, "discount": 100}]
    preview = quote(http, headers, customer_id, items)
    result = sale(http, headers, customer_id, items, preview["quote"], key=key, payment_received=10000)
    assert result.status_code == 201, result.text
    return result.json()


def test_cancellation_preserves_history_and_reintegrates_inactive_product(client):
    http, sessions = client
    headers = authenticate(http, "admin")
    product = create_product(http, headers, create_category(http, headers))
    invoice = make_invoice(http, headers, product["id"])
    assert http.delete(f"/api/products/{product['id']}", headers=headers).status_code == 200
    assert http.post(f"/api/invoices/{invoice['id']}/cancel", headers=headers, json={"reason": "  "}).status_code == 422
    result = http.post(f"/api/invoices/{invoice['id']}/cancel", headers=headers, json={"reason": "  Error de venta  "})
    assert result.status_code == 200, result.text
    cancelled = result.json()
    assert cancelled["status"] == "cancelled" and cancelled["cancellation_reason"] == "Error de venta"
    assert cancelled["cancelled_by_user_id"] == 1 and cancelled["cancelled_by_name"] == "Admin" and cancelled["cancelled_at"]
    assert cancelled["lines"] == invoice["lines"] and cancelled["total"] == invoice["total"]
    assert Decimal(http.get(f"/api/products/{product['id']}").json()["stock"]) == 10
    history = http.get(f"/api/products/{product['id']}/stock-movements").json()
    assert history["total"] == 3 and history["items"][0]["movement_type"] == "entry"
    assert history["items"][0]["invoice_id"] == invoice["id"]
    assert http.post(f"/api/invoices/{invoice['id']}/cancel", headers=headers, json={"reason": "Repetido"}).status_code == 409
    pdf = http.get(f"/api/invoices/{invoice['id']}/pdf")
    contents = " ".join(page.extract_text() for page in PdfReader(BytesIO(pdf.content)).pages)
    assert "ANULADA" in contents and "Error de venta" in contents and "NO FISCAL" in contents and "Admin" in contents
    with sessions() as db:
        for statement in ("UPDATE invoices SET total=1 WHERE id=:id", "DELETE FROM invoices WHERE id=:id",
                          "UPDATE invoice_details SET product_name='Cambiado' WHERE invoice_id=:id",
                          "DELETE FROM invoice_details WHERE invoice_id=:id",
                          "INSERT INTO invoice_details (invoice_id, product_id, product_name, quantity, unit_price, tax_rate, tax_amount, total) VALUES (:id, 1, 'Otro', 1, 1, 0, 0, 1)"):
            with pytest.raises(IntegrityError):
                db.execute(text(statement), {"id": invoice["id"]})
            db.rollback()


def test_history_permissions_filters_and_dominican_date(client):
    http, sessions = client
    assert http.get("/api/invoices").status_code == 401
    headers = authenticate(http, "admin")
    product = create_product(http, headers, create_category(http, headers))
    customer = http.post("/api/customers", headers=headers, json={"name": "Cliente Historial", "document_number": "101123456"}).json()
    first = make_invoice(http, headers, product["id"], customer_id=customer["id"])
    cashier = authenticate(http, "cashier")
    second = make_invoice(http, cashier, product["id"], key="history-sale-00002", quantity="1")
    assert http.get("/api/invoices").json()["total"] == 1
    assert http.get("/api/invoices", params={"user_id": 2}).status_code == 403
    assert http.get(f"/api/invoices/{first['id']}").status_code == 403
    assert http.get(f"/api/invoices/{first['id']}/pdf").status_code == 403
    assert http.post(f"/api/invoices/{second['id']}/cancel", headers=cashier, json={"reason": "No permitido"}).status_code == 403
    admin = authenticate(http, "admin")
    assert http.get("/api/invoices", params={"search": "101-123-456"}).json()["items"][0]["id"] == first["id"]
    assert http.get("/api/invoices", params={"search": "cliente historial"}).json()["total"] == 1
    assert http.get("/api/invoices", params={"user_id": 2, "payment_method": "cash"}).json()["items"][0]["id"] == second["id"]
    assert http.get("/api/invoices", params={"date_from": "2026-02-02", "date_to": "2026-02-01"}).status_code == 422
    with sessions() as db:
        db.execute(text("INSERT INTO invoices (invoice_number, customer_id, user_id, issued_at, subtotal, tax_amount, total, payment_method) VALUES ('TZ-A', 1, 1, '2026-01-02 03:59:59', 0, 0, 0, 'card'), ('TZ-B', 1, 1, '2026-01-02 04:00:00', 0, 0, 0, 'card')"))
        db.commit()
    result = http.get("/api/invoices", params={"date_from": "2026-01-01", "date_to": "2026-01-01", "payment_method": "card"}).json()
    assert result["total"] == 1 and result["items"][0]["invoice_number"] == "TZ-A"
    result = http.get("/api/invoices", params={"sort": "total", "order": "desc", "page_size": 1}).json()
    assert result["total"] == 4 and len(result["items"]) == 1
    assert http.post(f"/api/invoices/{first['id']}/cancel", json={"reason": "Sin CSRF"}).status_code == 403
    assert http.get("/api/invoices", params={"status": "issued"}).json()["total"] == 4
    assert http.post(f"/api/invoices/{first['id']}/cancel", headers=admin, json={"reason": "Cambio"}).status_code == 200
    assert http.get("/api/invoices", params={"status": "cancelled"}).json()["total"] == 1


def test_cancellation_rollback_and_concurrency(client):
    http, sessions = client
    headers = authenticate(http, "admin")
    product = create_product(http, headers, create_category(http, headers))
    invoice = make_invoice(http, headers, product["id"])
    with sessions() as db:
        db.execute(text("CREATE TRIGGER fail_return BEFORE INSERT ON inventory_movements WHEN NEW.movement_type='entry' AND NEW.invoice_id IS NOT NULL BEGIN SELECT RAISE(ABORT, 'test'); END"))
        db.commit()
    with pytest.raises(IntegrityError):
        http.post(f"/api/invoices/{invoice['id']}/cancel", headers=headers, json={"reason": "Error"})
    assert http.get(f"/api/invoices/{invoice['id']}").json()["status"] == "issued"
    assert Decimal(http.get(f"/api/products/{product['id']}").json()["stock"]) == 8
    with sessions() as db:
        db.execute(text("DROP TRIGGER fail_return"))
        db.commit()
    def attempt(_):
        with sessions() as db:
            try:
                return cancel_invoice(db, db.get(User, 1), invoice["id"], "Prueba concurrente")["status"]
            except HTTPException as exc:
                return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, range(2)))
    assert results.count("cancelled") == 1 and results.count(409) == 1
    assert Decimal(http.get(f"/api/products/{product['id']}").json()["stock"]) == 10
    with sessions() as db:
        assert db.execute(text("SELECT count(*) FROM inventory_movements WHERE invoice_id=:id AND movement_type='entry'"), {"id": invoice["id"]}).scalar_one() == 1


def test_legacy_invoice_without_proven_stock_exit_is_not_cancelled(client):
    http, sessions = client
    headers = authenticate(http, "admin")
    product = create_product(http, headers, create_category(http, headers))
    with sessions() as db:
        db.execute(text("INSERT INTO invoices (id, invoice_number, customer_id, user_id, subtotal, tax_amount, total, payment_method, is_sealed) VALUES (42, 'OLD', 1, 1, 1, 0, 1, 'cash', 0)"))
        db.execute(text("INSERT INTO invoice_details (invoice_id, product_id, product_name, quantity, unit_price, tax_rate, tax_amount, total) VALUES (42, :product, 'Anterior', 1, 1, 0, 0, 1)"), {"product": product["id"]})
        db.execute(text("UPDATE invoices SET is_sealed=1 WHERE id=42"))
        db.commit()
    result = http.post("/api/invoices/42/cancel", headers=headers, json={"reason": "Revisión"})
    assert result.status_code == 409 and "salidas de inventario" in result.json()["detail"]
    assert Decimal(http.get(f"/api/products/{product['id']}").json()["stock"]) == 10
