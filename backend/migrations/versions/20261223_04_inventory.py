"""Store product prices in cents and add immutable inventory movements."""
from decimal import Decimal, InvalidOperation

from alembic import op
import sqlalchemy as sa

revision = "20261223_04"
down_revision = "20261223_03"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    categories = conn.execute(sa.text("SELECT id, name FROM categories ORDER BY id")).mappings().all()
    seen = {}
    for category in categories:
        name = " ".join(category["name"].split())
        key = name.casefold()
        if not key or key in seen:
            raise RuntimeError(f"Nombre de categoría vacío o duplicado en ID {category['id']}; revise los datos antes de migrar")
        seen[key] = category["id"]
    prices = []
    for product in conn.execute(sa.text("SELECT id, purchase_price, sale_price FROM products")).mappings():
        converted = {"id": product["id"]}
        for field in ("purchase_price", "sale_price"):
            try:
                amount = Decimal(str(product[field])) * 100
                if not amount.is_finite() or amount < 0 or amount != amount.to_integral_value() or amount > 99999999999999:
                    raise ValueError()
            except (InvalidOperation, ValueError):
                raise RuntimeError(f"Precio incompatible en producto ID {product['id']}; revise los datos antes de migrar")
            converted[field] = int(amount)
        prices.append(converted)
    op.add_column("categories", sa.Column("name_key", sa.String(450), nullable=False, server_default=""))
    for category in categories:
        name = " ".join(category["name"].split())
        conn.execute(sa.text("UPDATE categories SET name = :name, name_key = :key WHERE id = :id"), {"name": name, "key": name.casefold(), "id": category["id"]})
    op.create_index("ux_categories_name_key", "categories", ["name_key"], unique=True)
    for price in prices:
        conn.execute(sa.text("UPDATE products SET purchase_price = :purchase_price, sale_price = :sale_price WHERE id = :id"), price)
    for action in ("INSERT", "UPDATE OF purchase_price, sale_price"):
        trigger = "insert" if action == "INSERT" else "update"
        op.execute(f"""CREATE TRIGGER products_prices_{trigger} BEFORE {action} ON products
            WHEN typeof(NEW.purchase_price) != 'integer' OR typeof(NEW.sale_price) != 'integer'
            BEGIN SELECT RAISE(ABORT, 'Los precios deben expresarse en centavos enteros'); END""")
    op.create_table("inventory_movements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("movement_type", sa.String(20), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("previous_stock", sa.Numeric(14, 3), nullable=False),
        sa.Column("resulting_stock", sa.Numeric(14, 3), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.CheckConstraint("movement_type IN ('initial', 'entry', 'exit', 'correction')", name="ck_inventory_movement_type"),
        sa.CheckConstraint("quantity >= 0 AND (movement_type = 'correction' OR quantity > 0)", name="ck_inventory_quantity"),
        sa.CheckConstraint("previous_stock >= 0 AND resulting_stock >= 0", name="ck_inventory_nonnegative"),
        sa.CheckConstraint("length(trim(reason)) > 0", name="ck_inventory_reason"))
    op.create_index("ix_inventory_movements_product_id", "inventory_movements", ["product_id"])
    op.create_index("ix_inventory_movements_user_id", "inventory_movements", ["user_id"])
    op.execute("CREATE TRIGGER inventory_no_update BEFORE UPDATE ON inventory_movements BEGIN SELECT RAISE(ABORT, 'Movimiento inmutable'); END")
    op.execute("CREATE TRIGGER inventory_no_delete BEFORE DELETE ON inventory_movements BEGIN SELECT RAISE(ABORT, 'Movimiento inmutable'); END")


def downgrade():
    op.execute("DROP TRIGGER inventory_no_update")
    op.execute("DROP TRIGGER inventory_no_delete")
    op.drop_table("inventory_movements")
    op.execute("DROP TRIGGER products_prices_insert")
    op.execute("DROP TRIGGER products_prices_update")
    op.execute("UPDATE products SET purchase_price = purchase_price / 100.0, sale_price = sale_price / 100.0")
    op.drop_index("ux_categories_name_key", table_name="categories")
    op.drop_column("categories", "name_key")
