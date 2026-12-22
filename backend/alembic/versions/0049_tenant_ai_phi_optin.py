"""Add per-clinic opt-in for clinical AI PHI processing."""
from alembic import op
import sqlalchemy as sa

revision = "0049_tenant_ai_phi_optin"
down_revision = "0048_pathology"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "tenants",
        sa.Column("ai_phi_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    op.drop_column("tenants", "ai_phi_enabled")
