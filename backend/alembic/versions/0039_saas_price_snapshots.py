"""Preserve contracted SaaS subscription pricing when catalog prices change.

Revision ID: 0039_saas_price_snapshots
Revises: 0038_privacy_rights_retention
"""
from alembic import op
import sqlalchemy as sa

revision = "0039_saas_price_snapshots"
down_revision = "0038_privacy_rights_retention"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("saas_subscriptions", sa.Column("plan_code_snapshot", sa.String(32)))
    op.add_column("saas_subscriptions", sa.Column("plan_name_snapshot", sa.String(100)))
    op.add_column("saas_subscriptions", sa.Column("currency", sa.String(8), nullable=False, server_default="USD"))
    op.add_column("saas_subscriptions", sa.Column("unit_amount_cents", sa.Integer()))

    op.execute("""
        UPDATE saas_subscriptions AS subscription
        SET plan_code_snapshot = plan.code,
            plan_name_snapshot = plan.name,
            currency = plan.currency,
            unit_amount_cents = CASE
                WHEN subscription.billing_interval = 'year' THEN plan.yearly_price_cents
                ELSE plan.monthly_price_cents
            END
        FROM saas_plans AS plan
        WHERE plan.id = subscription.plan_id
    """)


def downgrade() -> None:
    op.drop_column("saas_subscriptions", "unit_amount_cents")
    op.drop_column("saas_subscriptions", "currency")
    op.drop_column("saas_subscriptions", "plan_name_snapshot")
    op.drop_column("saas_subscriptions", "plan_code_snapshot")
