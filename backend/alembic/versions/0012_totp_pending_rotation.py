"""Store pending TOTP credentials separately during rotation.

Revision ID: 0012_totp_pending_rotation
Revises: 0011_expand_totp_secret
"""
from alembic import op
import sqlalchemy as sa

revision = "0012_totp_pending_rotation"
down_revision = "0011_expand_totp_secret"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "two_factor_secrets",
        sa.Column("pending_secret", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "two_factor_secrets",
        sa.Column("pending_backup_codes", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("two_factor_secrets", "pending_backup_codes")
    op.drop_column("two_factor_secrets", "pending_secret")
