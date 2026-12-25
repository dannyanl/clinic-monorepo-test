"""Prevent reuse of accepted authenticator time steps.

Revision ID: 0020_totp_replay_guard
Revises: 0019_unique_consent_signatures
"""
from alembic import op
import sqlalchemy as sa


revision = "0020_totp_replay_guard"
down_revision = "0019_unique_consent_signatures"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "two_factor_secrets",
        sa.Column("last_used_step", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("two_factor_secrets", "last_used_step")
