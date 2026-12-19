"""Ignore out-of-order Stripe SaaS billing events.

Revision ID: 0040_saas_webhook_ordering
Revises: 0039_saas_price_snapshots
"""
from alembic import op
import sqlalchemy as sa

revision = "0040_saas_webhook_ordering"
down_revision = "0039_saas_price_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("saas_subscriptions", sa.Column("last_event_created", sa.Integer(), nullable=True))
    op.add_column("saas_invoices", sa.Column("last_event_created", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("saas_invoices", "last_event_created")
    op.drop_column("saas_subscriptions", "last_event_created")
