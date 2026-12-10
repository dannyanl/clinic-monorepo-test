"""Track provider transaction identifiers for refunds and disputes."""
from alembic import op
import sqlalchemy as sa


revision = "0017_payment_provider_transactions"
down_revision = "0016_payment_webhook_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payments", sa.Column("provider_transaction_ref", sa.String(length=255), nullable=True))
    op.create_index("ix_payments_provider_transaction_ref", "payments", ["provider_transaction_ref"])


def downgrade() -> None:
    op.drop_index("ix_payments_provider_transaction_ref", table_name="payments")
    op.drop_column("payments", "provider_transaction_ref")
