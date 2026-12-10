"""Expand TOTP secret storage for encrypted values.

Revision ID: 0011_expand_totp_secret
Revises: 0010_token_version
"""
from alembic import op
from sqlalchemy import String

revision = "0011_expand_totp_secret"
down_revision = "0010_token_version"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "two_factor_secrets", "secret",
        existing_type=String(length=64),
        type_=String(length=255),
        existing_nullable=False,
    )


def downgrade() -> None:
    # Ciphertext cannot safely be truncated back to 64 characters.
    # Keep the wider column to avoid destroying active MFA credentials.
    pass
