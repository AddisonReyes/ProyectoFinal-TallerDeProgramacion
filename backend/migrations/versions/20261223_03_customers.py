"""Normalize customer documents and identify the protected final consumer."""
import re

from alembic import op
import sqlalchemy as sa

revision = "20261223_03"
down_revision = "20261223_02"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    rows = connection.execute(sa.text("SELECT id, name, document_number FROM customers ORDER BY id")).mappings().all()
    documents = {}
    updates = []
    final_ids = []
    for row in rows:
        if " ".join(row["name"].split()).casefold() == "consumidor final":
            final_ids.append(row["id"])
        raw = row["document_number"]
        normalized = re.sub(r"[\s-]", "", raw) if raw is not None else ""
        if normalized and not re.fullmatch(r"(?:[0-9]{9}|[0-9]{11})", normalized):
            raise RuntimeError(f"Documento inválido en cliente ID {row['id']}; corrija los datos antes de migrar")
        if normalized in documents:
            raise RuntimeError(f"Documentos duplicados en clientes ID {documents[normalized]} y {row['id']}; corrija los datos antes de migrar")
        if normalized:
            documents[normalized] = row["id"]
        updates.append({"id": row["id"], "document": normalized or None})
    if len(final_ids) > 1:
        raise RuntimeError("Hay más de un cliente llamado Consumidor final; resuélvalo antes de migrar")

    op.add_column("customers", sa.Column("is_final_consumer", sa.Boolean(), nullable=False, server_default=sa.false()))
    for update in updates:
        connection.execute(sa.text("UPDATE customers SET document_number = :document WHERE id = :id"), update)
    op.drop_index("ix_customers_document_number", table_name="customers")
    op.create_index("ux_customers_document_number", "customers", ["document_number"], unique=True, sqlite_where=sa.text("document_number IS NOT NULL"))
    op.create_index("ux_customers_final_consumer", "customers", ["is_final_consumer"], unique=True, sqlite_where=sa.text("is_final_consumer = 1"))
    if final_ids:
        connection.execute(sa.text("UPDATE customers SET name = 'Consumidor final', is_final_consumer = 1, is_active = 1 WHERE id = :id"), {"id": final_ids[0]})
    else:
        connection.execute(sa.text("INSERT INTO customers (name, is_final_consumer, is_active) VALUES ('Consumidor final', 1, 1)"))
    op.execute("""CREATE TRIGGER customers_protect_final_update BEFORE UPDATE ON customers
        WHEN OLD.is_final_consumer = 1 AND (NEW.is_final_consumer != 1 OR NEW.is_active != 1 OR NEW.name != 'Consumidor final')
        BEGIN SELECT RAISE(ABORT, 'Consumidor final protegido'); END""")
    op.execute("""CREATE TRIGGER customers_protect_final_delete BEFORE DELETE ON customers
        WHEN OLD.is_final_consumer = 1
        BEGIN SELECT RAISE(ABORT, 'Consumidor final protegido'); END""")
    for action in ("INSERT", "UPDATE OF document_number"):
        trigger = "insert" if action == "INSERT" else "update"
        op.execute(f"""CREATE TRIGGER customers_document_{trigger} BEFORE {action} ON customers
            WHEN NEW.document_number IS NOT NULL AND
                (length(NEW.document_number) NOT IN (9, 11) OR NEW.document_number GLOB '*[^0-9]*')
            BEGIN SELECT RAISE(ABORT, 'Documento inválido'); END""")


def downgrade():
    op.execute("DROP TRIGGER customers_document_insert")
    op.execute("DROP TRIGGER customers_document_update")
    op.execute("DROP TRIGGER customers_protect_final_update")
    op.execute("DROP TRIGGER customers_protect_final_delete")
    op.drop_index("ux_customers_final_consumer", table_name="customers")
    op.drop_index("ux_customers_document_number", table_name="customers")
    op.create_index("ix_customers_document_number", "customers", ["document_number"])
    op.drop_column("customers", "is_final_consumer")
