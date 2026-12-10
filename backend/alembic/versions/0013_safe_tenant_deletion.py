"""Add reversible clinic deletion metadata.

Revision ID: 0013_safe_tenant_deletion
Revises: 0012_totp_pending_rotation
"""
from alembic import op
import sqlalchemy as sa

revision = "0013_safe_tenant_deletion"
down_revision = "0012_totp_pending_rotation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenants",
        sa.Column("deletion_requested_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "tenants",
        sa.Column(
            "deletion_requested_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("tenants", sa.Column("deletion_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("tenants", "deletion_reason")
    op.drop_column("tenants", "deletion_requested_by_id")
    op.drop_column("tenants", "deletion_requested_at")
