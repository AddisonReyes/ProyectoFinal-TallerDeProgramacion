import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.security import hasher
from app.database import get_db
from app.main import app
from app.models import User
from app.routers.auth import _attempts

BACKEND = Path(__file__).resolve().parents[1]
SECRET = "test-secret-" * 4
PASSWORD = "contraseña segura 123"


@pytest.fixture
def client(tmp_path, monkeypatch):
    path = tmp_path / "customers.db"
    database_url = f"sqlite:///{path.as_posix()}"
    monkeypatch.setenv("JWT_SECRET", SECRET)
    env = {**os.environ, "DATABASE_URL": database_url}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True, capture_output=True)
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
    sessions = sessionmaker(bind=engine)
    with sessions() as db:
        db.add_all([User(username="admin", full_name="Admin", role="admin", password_hash=hasher.hash(PASSWORD)),
                    User(username="cashier", full_name="Cajero", role="cashier", password_hash=hasher.hash(PASSWORD))])
        db.commit()
    def override_db():
        with sessions() as db:
            yield db
    app.dependency_overrides[get_db] = override_db
    _attempts.clear()
    with TestClient(app, headers={"Origin": "http://localhost:3000"}) as test_client:
        yield test_client, sessions
    app.dependency_overrides.clear()
    engine.dispose()


def authenticate(client, username):
    result = client.post("/api/auth/login", json={"username": username, "password": PASSWORD})
    assert result.status_code == 200
    return {"X-CSRF-Token": result.json()["csrf_token"]}


@pytest.mark.parametrize("role", ["admin", "cashier"])
def test_crud_and_access_for_both_roles(client, role):
    http, _ = client
    assert http.get("/api/customers").status_code == 401
    headers = authenticate(http, role)
    assert http.post("/api/customers", json={"name": "Sin CSRF"}).status_code == 403
    result = http.post("/api/customers", headers=headers, json={"name": "  Ana Pérez  ", "document_number": "001-1234567-8", "phone": " 8091234567 ", "email": "ana@example.com", "address": "Santo Domingo"})
    assert result.status_code == 201
    customer = result.json()
    assert customer["name"] == "Ana Pérez" and customer["document_number"] == "00112345678" and customer["phone"] == "8091234567"
    customer_id = customer["id"]
    assert http.get(f"/api/customers/{customer_id}").json()["email"] == "ana@example.com"
    result = http.patch(f"/api/customers/{customer_id}", headers=headers, json={"phone": "", "address": "Nueva dirección"})
    assert result.status_code == 200 and result.json()["phone"] is None
    assert http.delete(f"/api/customers/{customer_id}", headers=headers).json()["is_active"] is False
    assert http.patch(f"/api/customers/{customer_id}/activate", headers=headers).json()["is_active"] is True
    assert http.get("/api/customers/9999").status_code == 404


def test_validation_duplicate_and_protected_customer(client):
    http, _ = client
    headers = authenticate(http, "admin")
    for payload in ({"name": " "}, {"name": "A", "document_number": "123"}, {"name": "A", "document_number": "１２３４５６７８９"}, {"name": "A", "email": "invalid"}):
        assert http.post("/api/customers", headers=headers, json=payload).status_code == 422
    assert http.post("/api/customers", headers=headers, json={"name": "A", "document_number": "1-01-12345-6"}).status_code == 201
    assert http.post("/api/customers", headers=headers, json={"name": "B", "document_number": "101123456"}).status_code == 409
    created = http.post("/api/customers", headers=headers, json={"name": "C"})
    assert created.status_code == 201
    customer_id = created.json()["id"]
    assert http.patch(f"/api/customers/{customer_id}", headers=headers, json={"document_number": "101 123 456"}).status_code == 409
    assert http.patch(f"/api/customers/{customer_id}", headers=headers, json={"name": None}).status_code == 422
    assert http.patch(f"/api/customers/{customer_id}", json={"name": "Sin CSRF"}).status_code == 403
    assert http.post("/api/customers", headers=headers, json={"name": "D"}).status_code == 201
    final = http.get("/api/customers", params={"search": "Consumidor final"}).json()["items"][0]
    assert final["is_final_consumer"] is True
    assert http.get("/api/customers", params={"is_final_consumer": "true"}).json()["items"][0]["id"] == final["id"]
    assert http.delete(f"/api/customers/{final['id']}", headers=headers).status_code == 400
    assert http.patch(f"/api/customers/{final['id']}", headers=headers, json={"name": "Otro"}).status_code == 400
    assert http.patch(f"/api/customers/{final['id']}", headers=headers, json={"is_active": False}).status_code == 422
    assert http.post("/api/customers", headers=headers, json={"name": " consumidor final "}).status_code == 400
    with pytest.raises(IntegrityError):
        with client[1]() as db:
            db.execute(text("INSERT INTO customers (name, document_number) VALUES ('Directo', '101-123456')"))


def test_search_pagination_order_and_history(client):
    http, sessions = client
    headers = authenticate(http, "cashier")
    for name, document, phone, email in [("Zeta", "123456789", "8091234567", "zeta@example.com"), ("Alba", "987654321", "8291112222", "alba@example.com")]:
        assert http.post("/api/customers", headers=headers, json={"name": name, "document_number": document, "phone": phone, "email": email}).status_code == 201
    for term, name in [("ALB", "Alba"), ("123-456-789", "Zeta"), ("809123", "Zeta"), ("ALBA@", "Alba")]:
        result = http.get("/api/customers", params={"search": term}).json()
        assert result["total"] == 1 and result["items"][0]["name"] == name
    results = http.get("/api/customers", params={"sort": "name", "order": "desc", "page_size": 1, "page": 1}).json()
    assert results["total"] == 3 and results["items"][0]["name"] == "Zeta"
    assert http.get("/api/customers", params={"sort": "created_at", "order": "desc", "page_size": 1, "page": 2}).status_code == 200
    customer_id = results["items"][0]["id"]
    with sessions() as db:
        db.execute(text("INSERT INTO invoices (invoice_number, customer_id, user_id, subtotal, tax_amount, total, payment_method) VALUES ('TEST', :id, 1, 10, 0, 10, 'cash')"), {"id": customer_id})
        db.commit()
    assert http.delete(f"/api/customers/{customer_id}", headers=headers).status_code == 200
    assert http.get("/api/customers", params={"is_active": "false"}).json()["items"][0]["id"] == customer_id
    with sessions() as db:
        assert db.execute(text("SELECT customer_id FROM invoices WHERE invoice_number = 'TEST'")).scalar_one() == customer_id
        with pytest.raises(IntegrityError):
            db.execute(text("DELETE FROM customers WHERE id = :id"), {"id": customer_id})


def test_migration_preserves_existing_history_and_checks_legacy_data(tmp_path):
    path = tmp_path / "legacy.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{path.as_posix()}"}
    def migrate(revision, check=True):
        return subprocess.run([sys.executable, "-m", "alembic", "upgrade", revision], cwd=BACKEND, env=env, capture_output=True, text=True, check=check)
    migrate("20261223_02")
    db = sqlite3.connect(path)
    db.execute("INSERT INTO users (id, username, password_hash, full_name, role) VALUES (1, 'a', 'h', 'A', 'admin')")
    db.execute("INSERT INTO customers (id, name, document_number) VALUES (5, ' consumidor final ', NULL), (6, 'Cliente', '001-1234567-8'), (7, 'Otro', '00112345678')")
    db.execute("INSERT INTO invoices (invoice_number, customer_id, user_id, subtotal, tax_amount, total, payment_method) VALUES ('OLD', 6, 1, 10, 0, 10, 'cash')")
    db.commit()
    result = migrate("head", check=False)
    assert result.returncode != 0 and "duplicados" in result.stderr
    assert "is_final_consumer" not in [row[1] for row in db.execute("PRAGMA table_info(customers)")]
    db.execute("UPDATE customers SET document_number = NULL WHERE id = 7")
    db.commit()
    migrate("head")
    assert db.execute("SELECT document_number FROM customers WHERE id = 6").fetchone()[0] == "00112345678"
    assert db.execute("SELECT customer_id FROM invoices WHERE invoice_number = 'OLD'").fetchone()[0] == 6
    assert db.execute("SELECT id, is_active FROM customers WHERE is_final_consumer = 1").fetchone() == (5, 1)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE customers SET is_active = 0 WHERE id = 5")
    db.close()
