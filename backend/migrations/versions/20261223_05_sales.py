"""Prepare invoices, receipt snapshots and sale-related inventory movements."""
import os
import re
from decimal import Decimal, InvalidOperation

from alembic import op
import sqlalchemy as sa

revision = "20261223_05"
down_revision = "20261223_04"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    conversions = {}
    for table, fields in (("invoices", ("subtotal", "discount", "tax_amount", "total")),
                          ("invoice_details", ("unit_price", "tax_amount", "discount", "total"))):
        rows = conn.execute(sa.text(f"SELECT id, {', '.join(fields)} FROM {table}")).mappings().all()
        conversions[table] = []
        for row in rows:
            converted = {"id": row["id"]}
            for field in fields:
                try:
                    value = Decimal(str(row[field])) * 100
                    if not value.is_finite() or value < 0 or value != value.to_integral_value() or value > 99999999999999:
                        raise ValueError()
                except (InvalidOperation, ValueError):
                    raise RuntimeError(f"Importe incompatible en {table}, ID {row['id']}; revise los datos antes de migrar")
                converted[field] = int(value)
            conversions[table].append(converted)
    numbers = conn.execute(sa.text("SELECT invoice_number FROM invoices")).scalars().all()
    last_number = max((int(match.group(1)) for number in numbers if (match := re.fullmatch(r"FAC-([0-9]+)", number))), default=0)
    if last_number > 999999999:
        raise RuntimeError("La numeración existente excede el límite admitido")

    for column in (sa.Column("idempotency_key", sa.String(128)), sa.Column("request_hash", sa.String(64)),
                   sa.Column("payment_received", sa.Integer()), sa.Column("change_due", sa.Integer()),
                   sa.Column("customer_name", sa.String(200)), sa.Column("customer_document", sa.String(30)),
                   sa.Column("customer_phone", sa.String(30)), sa.Column("customer_email", sa.String(255)), sa.Column("customer_address", sa.String(1000)),
                   sa.Column("cashier_name", sa.String(200)), sa.Column("establishment_name", sa.String(200))):
        op.add_column("invoices", column)
    op.add_column("products", sa.Column("price_version", sa.Integer(), nullable=False, server_default="0"))
    op.execute("""CREATE TRIGGER products_quote_version AFTER UPDATE OF sale_price, tax_rate ON products
        WHEN NEW.sale_price != OLD.sale_price OR NEW.tax_rate != OLD.tax_rate
        BEGIN UPDATE products SET price_version = OLD.price_version + 1 WHERE id = OLD.id; END""")
    op.create_index("ux_invoices_idempotency_key", "invoices", ["idempotency_key"], unique=True, sqlite_where=sa.text("idempotency_key IS NOT NULL"))
    op.execute("ALTER TABLE inventory_movements ADD COLUMN invoice_id INTEGER REFERENCES invoices(id)")
    op.create_index("ix_inventory_movements_invoice_id", "inventory_movements", ["invoice_id"])
    op.create_table("invoice_sequence", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("last_number", sa.Integer(), nullable=False),
                    sa.CheckConstraint("id = 1 AND last_number >= 0", name="ck_invoice_sequence_singleton"))
    conn.execute(sa.text("INSERT INTO invoice_sequence (id, last_number) VALUES (1, :last)"), {"last": last_number})
    for table, rows in conversions.items():
        fields = ("subtotal", "discount", "tax_amount", "total") if table == "invoices" else ("unit_price", "tax_amount", "discount", "total")
        statement = sa.text(f"UPDATE {table} SET " + ", ".join(f"{field} = :{field}" for field in fields) + " WHERE id = :id")
        for row in rows:
            conn.execute(statement, row)
    name = os.getenv("ESTABLISHMENT_NAME", "Punto de venta").strip()[:200] or "Punto de venta"
    conn.execute(sa.text("""UPDATE invoices SET
        customer_name = (SELECT name FROM customers WHERE id = invoices.customer_id),
        customer_document = (SELECT document_number FROM customers WHERE id = invoices.customer_id),
        customer_phone = (SELECT phone FROM customers WHERE id = invoices.customer_id),
        customer_email = (SELECT email FROM customers WHERE id = invoices.customer_id),
        customer_address = (SELECT address FROM customers WHERE id = invoices.customer_id),
        cashier_name = (SELECT full_name FROM users WHERE id = invoices.user_id), establishment_name = :name"""), {"name": name})
    for table, fields in (("invoices", ("subtotal", "discount", "tax_amount", "total")),
                          ("invoice_details", ("unit_price", "tax_amount", "discount", "total"))):
        condition = " OR ".join(f"typeof(NEW.{field}) != 'integer'" for field in fields)
        for action in ("INSERT", "UPDATE"):
            op.execute(f"""CREATE TRIGGER {table}_cents_{action.lower()} BEFORE {action} ON {table}
                WHEN {condition} BEGIN SELECT RAISE(ABORT, 'Los importes deben expresarse en centavos enteros'); END""")


def downgrade():
    for table in ("invoices", "invoice_details"):
        for action in ("insert", "update"):
            op.execute(f"DROP TRIGGER {table}_cents_{action}")
    conn = op.get_bind()
    for table, fields in (("invoices", ("subtotal", "discount", "tax_amount", "total")),
                          ("invoice_details", ("unit_price", "tax_amount", "discount", "total"))):
        rows = conn.execute(sa.text(f"SELECT id, {', '.join(fields)} FROM {table}")).mappings().all()
        statement = sa.text(f"UPDATE {table} SET " + ", ".join(f"{field} = :{field}" for field in fields) + " WHERE id = :id")
        for row in rows:
            values = {field: format(Decimal(str(row[field])) / Decimal("100"), ".2f") for field in fields}
            values["id"] = row["id"]
            conn.execute(statement, values)
    op.drop_table("invoice_sequence")
    op.execute("DROP TRIGGER products_quote_version")
    op.drop_column("products", "price_version")
    op.drop_index("ix_inventory_movements_invoice_id", table_name="inventory_movements")
    op.drop_column("inventory_movements", "invoice_id")
    op.drop_index("ux_invoices_idempotency_key", table_name="invoices")
    for column in ("establishment_name", "cashier_name", "customer_address", "customer_email", "customer_phone", "customer_document", "customer_name", "change_due", "payment_received", "request_hash", "idempotency_key"):
        op.drop_column("invoices", column)
