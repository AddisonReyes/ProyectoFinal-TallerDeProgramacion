"""Protect issued invoices and record internal cancellations."""
from alembic import op
import sqlalchemy as sa

revision = "20261223_06"
down_revision = "20261223_05"
branch_labels = None
depends_on = None

IMMUTABLE_COLUMNS = (
    "id", "invoice_number", "customer_id", "user_id", "issued_at", "subtotal", "discount", "tax_amount", "total",
    "payment_method", "idempotency_key", "request_hash", "payment_received", "change_due", "customer_name",
    "customer_document", "customer_phone", "customer_email", "customer_address", "cashier_name", "establishment_name", "created_at",
)


def upgrade():
    op.add_column("invoices", sa.Column("cancellation_reason", sa.String(1000)))
    op.execute("ALTER TABLE invoices ADD COLUMN cancelled_by_user_id INTEGER REFERENCES users(id)")
    op.create_index("ix_invoices_cancelled_by_user_id", "invoices", ["cancelled_by_user_id"])
    op.add_column("invoices", sa.Column("cancelled_by_name", sa.String(200)))
    op.add_column("invoices", sa.Column("is_sealed", sa.Boolean(), nullable=False, server_default=sa.true()))
    unchanged = " AND ".join(f"NEW.{column} IS OLD.{column}" for column in IMMUTABLE_COLUMNS)
    op.execute(f"""CREATE TRIGGER invoices_protect_update BEFORE UPDATE ON invoices
        WHEN NOT COALESCE((({unchanged}) AND (
          (OLD.is_sealed = 0 AND NEW.is_sealed = 1 AND OLD.status = 'issued' AND NEW.status = 'issued'
           AND NEW.cancelled_at IS NULL AND NEW.cancellation_reason IS NULL AND NEW.cancelled_by_user_id IS NULL AND NEW.cancelled_by_name IS NULL)
          OR
          (OLD.is_sealed = 1 AND NEW.is_sealed = 1 AND OLD.status = 'issued' AND NEW.status = 'cancelled'
           AND NEW.cancelled_at IS NOT NULL AND length(trim(NEW.cancellation_reason)) > 0
           AND NEW.cancelled_by_user_id IS NOT NULL AND length(trim(NEW.cancelled_by_name)) > 0))), 0)
        BEGIN SELECT RAISE(ABORT, 'Factura protegida'); END""")
    op.execute("CREATE TRIGGER invoices_no_delete BEFORE DELETE ON invoices BEGIN SELECT RAISE(ABORT, 'Factura protegida'); END")
    op.execute("""CREATE TRIGGER invoice_details_no_insert BEFORE INSERT ON invoice_details
        WHEN COALESCE((SELECT is_sealed FROM invoices WHERE id = NEW.invoice_id), 1) != 0
        BEGIN SELECT RAISE(ABORT, 'Factura protegida'); END""")
    op.execute("CREATE TRIGGER invoice_details_no_update BEFORE UPDATE ON invoice_details BEGIN SELECT RAISE(ABORT, 'Detalle protegido'); END")
    op.execute("CREATE TRIGGER invoice_details_no_delete BEFORE DELETE ON invoice_details BEGIN SELECT RAISE(ABORT, 'Detalle protegido'); END")


def downgrade():
    for trigger in ("invoice_details_no_delete", "invoice_details_no_update", "invoice_details_no_insert", "invoices_no_delete", "invoices_protect_update"):
        op.execute(f"DROP TRIGGER {trigger}")
    op.drop_column("invoices", "is_sealed")
    op.drop_column("invoices", "cancelled_by_name")
    op.drop_index("ix_invoices_cancelled_by_user_id", table_name="invoices")
    op.drop_column("invoices", "cancelled_by_user_id")
    op.drop_column("invoices", "cancellation_reason")
