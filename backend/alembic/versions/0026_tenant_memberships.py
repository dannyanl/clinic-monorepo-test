"""Add explicit clinic staff memberships; network grouping grants no PHI access.

Revision ID: 0026_tenant_memberships
Revises: 0025_tenant_scoped_locations
"""
from alembic import op
import sqlalchemy as sa

revision = "0026_tenant_memberships"
down_revision = "0025_tenant_scoped_locations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tenant_memberships",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("tenant_id", "user_id", name="uq_tenant_membership_tenant_user"),
    )
    op.create_index("ix_tenant_memberships_tenant_id", "tenant_memberships", ["tenant_id"])
    op.create_index("ix_tenant_memberships_user_id", "tenant_memberships", ["user_id"])
    op.execute("""
        INSERT INTO tenant_memberships (tenant_id, user_id, role, status)
        SELECT tenant_id, id, role, 'active' FROM users
         WHERE tenant_id IS NOT NULL
           AND role IN ('admin', 'doctor', 'receptionist', 'nurse', 'pharmacist')
        ON CONFLICT (tenant_id, user_id) DO NOTHING
    """)


def downgrade() -> None:
    op.drop_index("ix_tenant_memberships_user_id", table_name="tenant_memberships")
    op.drop_index("ix_tenant_memberships_tenant_id", table_name="tenant_memberships")
    op.drop_table("tenant_memberships")
