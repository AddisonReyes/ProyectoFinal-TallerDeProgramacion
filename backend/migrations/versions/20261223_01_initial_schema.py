"""Create the initial point-of-sale schema.

Revision ID: 20261223_01
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "20261223_01"
down_revision = None
branch_labels = None
depends_on = None


def timestamps():
    return [sa.Column("created_at", sa.DateTime(), server_default=sa.func.current_timestamp(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.func.current_timestamp(), nullable=False)]


def active_column(table):
    return sa.Column("is_active", sa.Boolean(create_constraint=True, name=f"ck_{table}_is_active"), server_default=sa.true(), nullable=False)


def upgrade():
    op.create_table("users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(100), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("role", sa.String(20), nullable=False), active_column("users"), *timestamps(),
        sa.CheckConstraint("role IN ('admin', 'cashier')", name="ck_users_role"))
    op.create_table("customers",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("name", sa.String(200), nullable=False),
        sa.Column("document_number", sa.String(30)), sa.Column("phone", sa.String(30)),
        sa.Column("email", sa.String(255)), sa.Column("address", sa.Text()), active_column("customers"), *timestamps())
    op.create_index("ix_customers_document_number", "customers", ["document_number"])
    op.create_table("categories",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("name", sa.String(150), nullable=False, unique=True),
        sa.Column("description", sa.Text()), active_column("categories"), *timestamps())
    op.create_table("products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code", sa.String(100), nullable=False, unique=True), sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()), sa.Column("purchase_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("sale_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("stock", sa.Numeric(14, 3), server_default="0", nullable=False),
        sa.Column("minimum_stock", sa.Numeric(14, 3), server_default="0", nullable=False),
        sa.Column("tax_rate", sa.Numeric(5, 2), server_default="0", nullable=False), active_column("products"), *timestamps(),
        sa.CheckConstraint("purchase_price >= 0", name="ck_products_purchase_price"),
        sa.CheckConstraint("sale_price >= 0", name="ck_products_sale_price"),
        sa.CheckConstraint("stock >= 0", name="ck_products_stock"),
        sa.CheckConstraint("minimum_stock >= 0", name="ck_products_minimum_stock"),
        sa.CheckConstraint("tax_rate BETWEEN 0 AND 100", name="ck_products_tax_rate"))
    op.create_index("ix_products_category_id", "products", ["category_id"])
    op.create_table("invoices",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("invoice_number", sa.String(100), nullable=False, unique=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("issued_at", sa.DateTime(), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column("subtotal", sa.Numeric(14, 2), nullable=False),
        sa.Column("discount", sa.Numeric(14, 2), server_default="0", nullable=False),
        sa.Column("tax_amount", sa.Numeric(14, 2), nullable=False), sa.Column("total", sa.Numeric(14, 2), nullable=False),
        sa.Column("payment_method", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), server_default="issued", nullable=False),
        sa.Column("cancelled_at", sa.DateTime()), *timestamps(),
        sa.CheckConstraint("subtotal >= 0", name="ck_invoices_subtotal"),
        sa.CheckConstraint("discount >= 0", name="ck_invoices_discount"),
        sa.CheckConstraint("tax_amount >= 0", name="ck_invoices_tax_amount"),
        sa.CheckConstraint("total >= 0", name="ck_invoices_total"),
        sa.CheckConstraint("payment_method IN ('cash', 'card', 'transfer')", name="ck_invoices_payment_method"),
        sa.CheckConstraint("status IN ('issued', 'cancelled')", name="ck_invoices_status"),
        sa.CheckConstraint("(status = 'issued' AND cancelled_at IS NULL) OR (status = 'cancelled' AND cancelled_at IS NOT NULL)", name="ck_invoices_cancelled_at"))
    op.create_index("ix_invoices_customer_id", "invoices", ["customer_id"])
    op.create_index("ix_invoices_user_id", "invoices", ["user_id"])
    op.create_table("invoice_details",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_name", sa.String(200), nullable=False), sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("unit_price", sa.Numeric(14, 2), nullable=False), sa.Column("tax_rate", sa.Numeric(5, 2), nullable=False),
        sa.Column("tax_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("discount", sa.Numeric(14, 2), server_default="0", nullable=False),
        sa.Column("total", sa.Numeric(14, 2), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_invoice_details_quantity"),
        sa.CheckConstraint("unit_price >= 0", name="ck_invoice_details_unit_price"),
        sa.CheckConstraint("tax_rate BETWEEN 0 AND 100", name="ck_invoice_details_tax_rate"),
        sa.CheckConstraint("tax_amount >= 0", name="ck_invoice_details_tax_amount"),
        sa.CheckConstraint("discount >= 0", name="ck_invoice_details_discount"),
        sa.CheckConstraint("total >= 0", name="ck_invoice_details_total"))
    op.create_index("ix_invoice_details_invoice_id", "invoice_details", ["invoice_id"])
    op.create_index("ix_invoice_details_product_id", "invoice_details", ["product_id"])


def downgrade():
    op.drop_table("invoice_details")
    op.drop_table("invoices")
    op.drop_table("products")
    op.drop_table("categories")
    op.drop_table("customers")
    op.drop_table("users")
