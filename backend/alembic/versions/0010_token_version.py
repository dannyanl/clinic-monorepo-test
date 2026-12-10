"""Single-session enforcement: add User.token_version

Revision ID: 0010_token_version
Revises: 0009_role_key
Create Date: 2026-09-15
"""
from sqlalchemy import text

from alembic import op

revision = "0010_token_version"
down_revision = "0009_role_key"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(text("""
        ALTER TABLE users ADD COLUMN IF NOT EXISTS token_version INTEGER NOT NULL DEFAULT 0
    """))


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(text("""
        ALTER TABLE users DROP COLUMN IF EXISTS token_version
    """))
