"""Track clinic onboarding completion.

Revision ID: 0028_clinic_onboarding
Revises: 0027_membership_invites
"""
from alembic import op
import sqlalchemy as sa

revision = "0028_clinic_onboarding"
down_revision = "0027_membership_invites"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("tenants", "status", existing_type=sa.String(length=16), type_=sa.String(length=32), existing_nullable=False)
    op.add_column(
        "tenants",
        sa.Column("onboarding_completed", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    op.drop_column("tenants", "onboarding_completed")
    op.execute("UPDATE tenants SET status='suspended' WHERE status='pending_verification'")
    op.alter_column("tenants", "status", existing_type=sa.String(length=32), type_=sa.String(length=16), existing_nullable=False)
