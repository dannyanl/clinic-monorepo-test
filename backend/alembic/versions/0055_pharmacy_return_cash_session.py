"""Link cash refunds to the session that actually paid them."""
from alembic import op
import sqlalchemy as sa

revision = "0055_pharmacy_return_cash_session"
down_revision = "0054_pharmacy_pos"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("pharmacy_sale_returns") as batch_op:
        batch_op.add_column(
            sa.Column(
                "cash_session_id",
                sa.Integer(),
                sa.ForeignKey("pharmacy_cash_sessions.id", ondelete="RESTRICT"),
                nullable=True,
            )
        )
        batch_op.create_index(
            "ix_pharmacy_sale_returns_cash_session_id",
            ["cash_session_id"],
            unique=False,
        )


def downgrade():
    with op.batch_alter_table("pharmacy_sale_returns") as batch_op:
        batch_op.drop_index("ix_pharmacy_sale_returns_cash_session_id")
        batch_op.drop_column("cash_session_id")
