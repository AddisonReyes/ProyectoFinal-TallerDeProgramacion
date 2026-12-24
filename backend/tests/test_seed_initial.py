import os
import secrets
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import sessionmaker

from app.core.security import hasher
from app.database import get_db
from app.main import app
from app.models import Category, Customer, InventoryMovement, Invoice, InvoiceDetail, Product, User
from app.seed_catalog import CASHIERS, CATALOG
from app.seed_initial import VERSION, seed
import app.seed_initial as seed_module
from app.services.invoices import DOMINICAN_TIME

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def environment(tmp_path, monkeypatch):
    path = tmp_path / "seed-test.db"
    url = f"sqlite:///{path.as_posix()}"
    monkeypatch.setenv("JWT_SECRET", secrets.token_urlsafe(48))
    env = {**os.environ, "DATABASE_URL": url}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True, capture_output=True)
    engine = create_engine(url)
    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
    sessions = sessionmaker(bind=engine, autoflush=False)
    password = secrets.token_urlsafe(24)
    hashed = hasher.hash(password)
    hashes = {name: hashed for name, _ in CASHIERS}
    hashes["demo.admin"] = hashed
    yield sessions, env, path, hashes, password
    engine.dispose()


def test_seed_full_integrity_and_reports(environment):
    sessions, env, path, hashes, password = environment
    before = datetime.now(timezone.utc)
    with sessions() as db:
        counts = seed(db, hashes, progress=lambda _: None)
    assert {key: counts[key] for key in ("categories", "products", "customers", "invoices", "cancelled", "details")} == {
        "categories": 9, "products": 80, "customers": 50, "invoices": 600, "cancelled": 30, "details": 2395}
    assert counts["movements"] >= 2755
    with sessions() as db:
        assert seed(db, {}, progress=lambda _: None) == {"already_seeded": True}
    with sessions() as db:
        assert not db.execute(text("PRAGMA foreign_key_check")).all()
        assert db.execute(text("SELECT version FROM seed_versions")).scalar_one() == VERSION
        assert Counter(db.execute(text("SELECT role, is_active FROM users")).all()) == {("admin", 1): 1, ("cashier", 1): 4, ("cashier", 0): 1}
        assert {row[0] for row in db.execute(select(Category.name))} == set(CATALOG) | {"Productos descontinuados"}
        assert {row[0] for row in db.execute(select(Product.name))} == {name for items in CATALOG.values() for name, _ in items}
        assert db.scalar(select(Category.is_active).where(Category.name == "Productos descontinuados")) is False
        products = db.scalars(select(Product)).all()
        assert sum(p.is_active and p.stock > p.minimum_stock for p in products) == 60
        assert sum(p.is_active and 0 < p.stock <= p.minimum_stock for p in products) == 10
        assert sum(p.is_active and p.stock == 0 for p in products) == 5
        assert sum(not p.is_active for p in products) == 5
        assert db.scalar(select(text("count(*)")).select_from(Customer).where(Customer.is_final_consumer.is_(False), Customer.is_active.is_(True))) == 45
        invoices_all = db.scalars(select(Invoice).order_by(Invoice.id)).all()
        assert Counter(i.payment_method for i in invoices_all) == {"cash": 330, "card": 180, "transfer": 90}
        assert Counter(i.status for i in invoices_all) == {"issued": 570, "cancelled": 30}
        assert any(i.discount > 0 for i in invoices_all) and any(i.discount == 0 for i in invoices_all)
        assert any(i.change_due == 0 for i in invoices_all) and any(i.change_due and i.change_due > 0 for i in invoices_all)
        assert {line.tax_rate for invoice in invoices_all for line in invoice.details} == {Decimal("0"), Decimal("18")}
        assert any({line.tax_rate for line in invoice.details} == {Decimal("0"), Decimal("18")} for invoice in invoices_all)
        assert [i.invoice_number for i in invoices_all] == [f"FAC-{i:06d}" for i in range(1, 601)]
        assert all(i.issued_at <= datetime.now(timezone.utc).replace(tzinfo=None) for i in invoices_all)
        local_today = before.astimezone(DOMINICAN_TIME).date()
        dates = [i.issued_at.replace(tzinfo=timezone.utc).astimezone(DOMINICAN_TIME).date() for i in invoices_all]
        assert sum(d == local_today for d in dates) >= 10
        assert sum(d == local_today - timedelta(days=1) for d in dates) >= 8
        assert all(sum(d >= local_today - timedelta(days=days-1) for d in dates) >= minimum for days, minimum in ((7, 40), (30, 90), (90, 250)))
        assert len({(d.year, d.month) for d in dates}) >= 12
        for invoice in invoices_all:
            assert 1 <= len(invoice.details) <= 7
            gross_sum = tax_sum = discount_sum = 0
            for line in invoice.details:
                gross = int((Decimal(line.unit_price) * line.quantity).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                tax = int((Decimal(gross - line.discount) * line.tax_rate / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                assert line.tax_amount == tax and line.total == gross - line.discount + tax
                gross_sum += gross
                tax_sum += tax
                discount_sum += line.discount
            assert (invoice.subtotal, invoice.tax_amount, invoice.discount, invoice.total) == (gross_sum, tax_sum, discount_sum, gross_sum - discount_sum + tax_sum)
            if invoice.status == "cancelled":
                assert invoice.cancelled_at >= invoice.issued_at and invoice.cancelled_by_user_id
            if invoice.payment_method == "cash":
                assert invoice.change_due == invoice.payment_received - invoice.total >= 0
            else:
                assert invoice.payment_received is None and invoice.change_due is None
        movements = db.scalars(select(InventoryMovement).order_by(InventoryMovement.id)).all()
        last = defaultdict(Decimal)
        last_date = {}
        for move in movements:
            assert move.previous_stock == last[move.product_id] and move.resulting_stock >= 0
            assert move.product_id not in last_date or move.created_at >= last_date[move.product_id]
            last_date[move.product_id] = move.created_at
            expected = move.previous_stock + move.quantity if move.movement_type in ("entry", "initial") else move.previous_stock - move.quantity if move.movement_type == "exit" else move.quantity
            assert move.resulting_stock == expected
            last[move.product_id] = move.resulting_stock
        assert all(last[p.id] == p.stock for p in products)
        for invoice in (item for item in invoices_all if item.status == "cancelled"):
            returned = {m.product_id: m.quantity for m in movements if m.invoice_id == invoice.id and m.movement_type == "entry"}
            assert returned == {line.product_id: line.quantity for line in invoice.details}
        assert len({i.customer_id for i in invoices_all}) > 20
        assert db.execute(text("SELECT count(*) FROM customers WHERE is_final_consumer=0 AND id NOT IN (SELECT customer_id FROM invoices)")).scalar_one() >= 10
    def override_db():
        yield from _session(sessions)
    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app, headers={"Origin": "http://localhost:3000"}) as http:
            assert http.post("/api/auth/login", json={"username": "demo.admin", "password": password}).status_code == 200
            assert http.get("/api/reports/summary").json()["invoice_count"] == 570
            assert http.get("/api/dashboard").json()["summary"]["invoice_count"] == 570
            assert http.get("/api/invoices", params={"status": "cancelled"}).json()["total"] == 30
            today = datetime.now(timezone.utc).astimezone(DOMINICAN_TIME).date().isoformat()
            assert http.get("/api/invoices", params={"date_from": today, "date_to": today}).json()["total"] >= 10
            for kind in ("sales", "top-products", "customers", "payment-methods", "inventory"):
                assert http.get(f"/api/reports/{kind}").status_code == 200
                assert http.get("/api/reports/export", params={"kind": kind, "format": "csv"}).content.startswith(bytes.fromhex("efbbbf"))
                assert http.get("/api/reports/export", params={"kind": kind, "format": "pdf"}).content.startswith(b"%PDF")
            assert http.get("/api/invoices/1/pdf").content.startswith(b"%PDF")
            assert http.post("/api/auth/login", json={"username": "demo.maria", "password": password}).status_code == 200
            assert http.get("/api/reports/summary").status_code == 403
            assert http.post("/api/auth/login", json={"username": "demo.ana", "password": password}).status_code == 401
    finally:
        app.dependency_overrides.clear()


def _session(sessions):
    with sessions() as db:
        yield db


def test_rollback_and_preexisting_data_protection(environment):
    sessions, env, path, hashes, password = environment
    with sessions() as db, pytest.raises(RuntimeError, match="Fallo de prueba"):
        seed(db, hashes, progress=lambda _: None, fail_after=3)
    with sessions() as db:
        for table in ("categories", "products", "invoices", "invoice_details", "inventory_movements", "users", "seed_versions"):
            assert db.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0
        assert db.execute(text("SELECT last_number FROM invoice_sequence")).scalar_one() == 0
        db.execute(text("INSERT INTO categories (name, name_key) VALUES ('Existente', 'existente')"))
        db.commit()
    with sessions() as db, pytest.raises(ValueError, match="datos comerciales"):
        seed(db, hashes, progress=lambda _: None)
    with sessions() as db:
        assert db.execute(text("SELECT name FROM categories")).scalar_one() == "Existente"
        assert db.execute(text("SELECT count(*) FROM seed_versions")).scalar_one() == 0


def test_cli_dry_run_does_not_write(environment):
    sessions, env, path, hashes, password = environment
    before = path.read_bytes()
    result = subprocess.run([sys.executable, "-m", "app.seed_initial", "--dry-run"], cwd=BACKEND,
                            env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "no se escribió" in result.stdout
    assert path.read_bytes() == before
    result = subprocess.run([sys.executable, "-m", "app.seed_initial"], cwd=BACKEND, env=env,
                            input="SEMBRAR\n", capture_output=True, text=True)
    assert result.returncode != 0 and "terminal interactiva" in result.stderr
    assert path.read_bytes() == before


def test_existing_admin_is_reused_without_modification(environment):
    sessions, env, path, hashes, password = environment
    with sessions() as db:
        admin = User(username="admin.original", full_name="Admin original", role="admin", password_hash=hashes["demo.admin"])
        db.add(admin)
        db.commit()
        original = (admin.id, admin.password_hash, admin.full_name, admin.session_version)
    del hashes["demo.admin"]
    with sessions() as db:
        result = seed(db, hashes, progress=lambda _: None)
        assert result["invoices"] == 600
    with sessions() as db:
        admin = db.get(User, original[0])
        assert (admin.id, admin.password_hash, admin.full_name, admin.session_version) == original
        assert db.scalar(select(text("count(*)")).select_from(User).where(User.role == "admin")) == 1


def test_cli_requires_explicit_confirmation(environment, monkeypatch):
    sessions, env, path, hashes, password = environment
    monkeypatch.setattr(seed_module, "SessionLocal", sessions)
    monkeypatch.setattr(seed_module, "DATABASE_URL", env["DATABASE_URL"])
    monkeypatch.setattr(sys, "argv", ["seed_initial"])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "no")
    def password_must_not_be_requested(_):
        raise AssertionError("No debe solicitarse contraseña sin confirmación")
    monkeypatch.setattr(seed_module, "_password", password_must_not_be_requested)
    before = path.read_bytes()
    seed_module.main()
    assert path.read_bytes() == before


def test_interactive_cli_runs_without_logging_passwords(environment, monkeypatch, capsys):
    sessions, env, path, hashes, password = environment
    monkeypatch.setattr(seed_module, "SessionLocal", sessions)
    monkeypatch.setattr(seed_module, "DATABASE_URL", env["DATABASE_URL"])
    monkeypatch.setattr(sys, "argv", ["seed_initial"])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "SEMBRAR")
    monkeypatch.setattr(seed_module, "getpass", lambda _: password)
    seed_module.main()
    output = capsys.readouterr()
    assert password not in output.out and password not in output.err
    assert "600" in output.out and "Resumen" in output.out
    with sessions() as db:
        assert db.execute(text("SELECT count(*) FROM invoices")).scalar_one() == 600
        assert db.execute(text("SELECT version FROM seed_versions")).scalar_one() == VERSION
