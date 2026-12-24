"""Record successful, atomic data-seeder executions."""
from alembic import op
import sqlalchemy as sa

revision = "20261224_07"
down_revision = "20261223_06"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "seed_versions",
        sa.Column("version", sa.String(100), primary_key=True),
        sa.Column("completed_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
    )


def downgrade():
    op.drop_table("seed_versions")
