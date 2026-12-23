import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text

from app.database import engine

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def migrated_db(tmp_path):
    path = tmp_path / "test.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{path.as_posix()}"}
    def alembic(*args):
        return subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=env, check=True, capture_output=True, text=True)
    alembic("upgrade", "head")
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys=ON")
    yield connection, alembic
    connection.close()


def insert_example(db):
    db.execute("INSERT INTO users (id, username, password_hash, full_name, role) VALUES (1, 'ana', 'hash', 'Ana', 'admin')")
    db.execute("INSERT INTO customers (id, name) VALUES (42, 'Cliente')")
    db.execute("INSERT INTO categories (id, name) VALUES (1, 'General')")
    db.execute("INSERT INTO products (id, category_id, code, name, purchase_price, sale_price, tax_rate) VALUES (1, 1, 'P1', 'Original', 5, 10, 18)")
    db.execute("INSERT INTO invoices (id, invoice_number, customer_id, user_id, subtotal, tax_amount, total, payment_method, is_sealed) VALUES (1, 'F1', 42, 1, 10, 2, 12, 'cash', 0)")
    db.execute("INSERT INTO invoice_details (id, invoice_id, product_id, product_name, quantity, unit_price, tax_rate, tax_amount, total) VALUES (1, 1, 1, 'Original', 1, 10, 18, 2, 12)")
    db.execute("UPDATE invoices SET is_sealed=1 WHERE id=1")
    db.commit()


def test_engine_enables_foreign_keys():
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar_one() == 1


def test_migration_constraints_and_history(migrated_db):
    db, _ = migrated_db
    insert_example(db)
    invalid_statements = [
        "UPDATE products SET sale_price = -1 WHERE id = 1",
        "UPDATE products SET stock = -1 WHERE id = 1",
        "UPDATE products SET tax_rate = 101 WHERE id = 1",
        "UPDATE invoice_details SET quantity = 0 WHERE id = 1",
        "UPDATE invoices SET discount = -1 WHERE id = 1",
        "UPDATE invoices SET status = 'cancelled' WHERE id = 1",
        "UPDATE users SET role = 'other' WHERE id = 1",
        "INSERT INTO users (username, password_hash, full_name, role) VALUES ('ana', 'x', 'X', 'cashier')",
        "INSERT INTO products (category_id, code, name, purchase_price, sale_price) VALUES (99, 'P2', 'X', 1, 1)",
        "DELETE FROM products WHERE id = 1",
        "DELETE FROM invoices WHERE id = 1",
        "DELETE FROM users WHERE id = 1",
    ]
    for statement in invalid_statements:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(statement)
        db.rollback()
    db.execute("UPDATE products SET name = 'Nuevo', sale_price = 20, tax_rate = 0 WHERE id = 1")
    assert db.execute("SELECT product_name, unit_price, tax_rate FROM invoice_details").fetchone() == ("Original", 10, 18)


def test_migration_downgrade_and_upgrade(migrated_db):
    db, alembic = migrated_db
    db.close()
    alembic("downgrade", "base")
    alembic("upgrade", "head")
    result = alembic("check")
    assert "No new upgrade operations detected" in (result.stdout + result.stderr)
