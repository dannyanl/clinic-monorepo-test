"""Require accepted invitations and restrict memberships to staff roles.

Revision ID: 0027_membership_invitation_defaults
Revises: 0026_tenant_memberships
"""
from alembic import op
import sqlalchemy as sa

revision = "0027_membership_invitation_defaults"
down_revision = "0026_tenant_memberships"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Legacy admin rows were backfilled for the home clinic and are redundant;
    # platform/clinic administrators must never be delegated as memberships.
    op.execute("DELETE FROM tenant_memberships WHERE role NOT IN ('doctor', 'receptionist', 'nurse', 'pharmacist')")
    op.alter_column(
        "tenant_memberships", "status",
        existing_type=sa.String(length=16),
        server_default="pending",
        existing_nullable=False,
    )
    op.create_check_constraint(
        "ck_tenant_memberships_staff_role",
        "tenant_memberships",
        "role IN ('doctor', 'receptionist', 'nurse', 'pharmacist')",
    )
    op.create_check_constraint(
        "ck_tenant_memberships_status",
        "tenant_memberships",
        "status IN ('pending', 'active', 'revoked')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_tenant_memberships_status", "tenant_memberships", type_="check")
    op.drop_constraint("ck_tenant_memberships_staff_role", "tenant_memberships", type_="check")
    op.alter_column(
        "tenant_memberships", "status",
        existing_type=sa.String(length=16),
        server_default="active",
        existing_nullable=False,
    )
