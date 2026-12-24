from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from test_customers import authenticate, client
from test_catalog import create_category, create_product
from app.models import User
from app.schemas.invoice import InvoiceCreate, PreviewRequest
from app.services.cancellation import cancel_invoice
from app.services.catalog import create_product as create_historical_product
from app.services.invoices import emit, preview
from app.services.transactions import managed_transaction


def make_sale(db, product_id, issued_at):
    actor = db.get(User, 1)
    items = [{"product_id": product_id, "quantity": "2", "discount": 50}]
    request = PreviewRequest(customer_id=1, items=items)
    token = preview(db, actor, request)["quote"]
    body = InvoiceCreate(customer_id=1, items=items, quote=token,
                         payment_method="cash", payment_received=10000)
    return emit(db, actor, body, "managed-sale-00001", issued_at=issued_at)


def historical_product(sessions, category_id):
    with sessions() as db:
        with managed_transaction(db):
            return create_historical_product(db, db.get(User, 1), {
                "category_id": category_id, "code": "HIST", "name": "Histórico",
                "purchase_price": 500, "sale_price": 1050, "tax_rate": Decimal("18"),
                "minimum_stock": Decimal("1"), "initial_stock": Decimal("10"),
            }, created_at=datetime.now(timezone.utc) - timedelta(days=5))


def test_managed_rollback_covers_sale_cancellation_and_sequence(client):
    http, sessions = client
    headers = authenticate(http, "admin")
    product = historical_product(sessions, create_category(http, headers))
    issued = datetime.now(timezone.utc) - timedelta(days=3)
    with sessions() as db, pytest.raises(RuntimeError, match="test failure"):
        with managed_transaction(db):
            invoice = make_sale(db, product["id"], issued)
            cancel_invoice(db, db.get(User, 1), invoice["id"], "Error", cancelled_at=issued + timedelta(hours=1))
            raise RuntimeError("test failure")
    with sessions() as db:
        assert db.execute(text("SELECT count(*) FROM invoices")).scalar_one() == 0
        assert db.execute(text("SELECT last_number FROM invoice_sequence")).scalar_one() == 0
        assert db.execute(text("SELECT stock FROM products WHERE id=:id"), {"id": product["id"]}).scalar_one() == 10
        assert db.execute(text("SELECT count(*) FROM inventory_movements WHERE invoice_id IS NOT NULL")).scalar_one() == 0


def test_historical_sale_cancellation_and_sealed_protection(client):
    http, sessions = client
    headers = authenticate(http, "admin")
    product = historical_product(sessions, create_category(http, headers))
    issued = (datetime.now(timezone.utc) - timedelta(days=3)).replace(microsecond=0)
    cancelled = issued + timedelta(hours=1)
    with sessions() as db:
        with managed_transaction(db):
            invoice = make_sale(db, product["id"], issued)
            cancel_invoice(db, db.get(User, 1), invoice["id"], "Error", cancelled_at=cancelled)
    with sessions() as db:
        row = db.execute(text("SELECT issued_at, cancelled_at FROM invoices WHERE id=:id"), {"id": invoice["id"]}).one()
        assert datetime.fromisoformat(row[0]) == issued.replace(tzinfo=None)
        assert datetime.fromisoformat(row[1]) == cancelled.replace(tzinfo=None)
        movements = db.execute(text("SELECT movement_type, created_at FROM inventory_movements WHERE invoice_id=:id ORDER BY id"), {"id": invoice["id"]}).all()
        assert [(kind, datetime.fromisoformat(date)) for kind, date in movements] == [
            ("exit", issued.replace(tzinfo=None)), ("entry", cancelled.replace(tzinfo=None))]
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE invoices SET issued_at='2000-01-01' WHERE id=:id"), {"id": invoice["id"]})
        db.rollback()


def test_historical_time_requires_internal_context_and_rejects_future(client):
    http, sessions = client
    headers = authenticate(http, "admin")
    product = create_product(http, headers, create_category(http, headers))
    with sessions() as db:
        with pytest.raises(ValueError, match="transacción interna"):
            make_sale(db, product["id"], datetime.now(timezone.utc) - timedelta(days=1))
    with sessions() as db:
        with pytest.raises(ValueError, match="futuro"), managed_transaction(db):
            make_sale(db, product["id"], datetime.now(timezone.utc) + timedelta(days=1))
