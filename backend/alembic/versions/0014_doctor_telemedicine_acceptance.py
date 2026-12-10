"""Persist doctor telemedicine acceptance."""
from alembic import op
import sqlalchemy as sa


revision = "0014_doctor_telemedicine_acceptance"
down_revision = "0013_safe_tenant_deletion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "doctors",
        sa.Column(
            "accepts_telemedicine",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("doctors", "accepts_telemedicine")
