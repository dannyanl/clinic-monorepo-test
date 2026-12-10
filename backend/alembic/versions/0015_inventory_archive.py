"""Archive inventory items without deleting movement history."""
from alembic import op
import sqlalchemy as sa


revision = "0015_inventory_archive"
down_revision = "0014_doctor_telemedicine"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "inventory_items",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    op.drop_column("inventory_items", "is_active")
