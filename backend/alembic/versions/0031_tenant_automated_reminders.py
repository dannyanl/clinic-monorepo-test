"""Tenant-scoped reminder policies and idempotent delivery tracking.

Revision ID: 0031_tenant_automated_reminders
Revises: 0030_clinical_vitals
"""
from alembic import op
import sqlalchemy as sa

revision = "0031_tenant_automated_reminders"
down_revision = "0030_clinical_vitals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("reminder_policies", sa.Column(
        "tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True
    ))
    op.create_index("ix_reminder_policies_tenant_id", "reminder_policies", ["tenant_id"])
    op.create_table(
        "reminder_deliveries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("appointment_id", sa.Integer(), sa.ForeignKey("appointments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", sa.Integer(), sa.ForeignKey("reminder_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("attempted_at", sa.DateTime(timezone=True)),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("error", sa.String(500)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("appointment_id", "policy_id", "channel",
                            name="uq_reminder_delivery_appointment_policy_channel"),
    )
    op.create_index("ix_reminder_deliveries_tenant_id", "reminder_deliveries", ["tenant_id"])
    op.create_index("ix_reminder_deliveries_appointment_id", "reminder_deliveries", ["appointment_id"])


def downgrade() -> None:
    op.drop_index("ix_reminder_deliveries_appointment_id", table_name="reminder_deliveries")
    op.drop_index("ix_reminder_deliveries_tenant_id", table_name="reminder_deliveries")
    op.drop_table("reminder_deliveries")
    op.drop_index("ix_reminder_policies_tenant_id", table_name="reminder_policies")
    op.drop_column("reminder_policies", "tenant_id")
