"""Add ClinicRole.role_key for base-role permission overrides

Revision ID: 0009_role_key
Revises: 0008_reminder_policy_boolean
Create Date: 2026-09-14
"""
from alembic import op
from sqlalchemy import text

revision = "0009_role_key"
down_revision = "0008_reminder_policy_boolean"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(text("""
        ALTER TABLE clinic_roles ADD COLUMN IF NOT EXISTS role_key VARCHAR(32)
    """))


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(text("""
        ALTER TABLE clinic_roles DROP COLUMN IF EXISTS role_key
    """))