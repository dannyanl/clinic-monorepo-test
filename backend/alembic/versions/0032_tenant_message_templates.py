"""Tenant-owned editable message templates.

Revision ID: 0032_tenant_message_templates
Revises: 0031_tenant_automated_reminders
"""
from alembic import op
import sqlalchemy as sa

revision = "0032_tenant_message_templates"
down_revision = "0031_tenant_automated_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("message_templates", sa.Column(
        "tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True
    ))
    op.add_column("message_templates", sa.Column(
        "name", sa.String(120), nullable=False, server_default="Custom message"
    ))
    op.add_column("message_templates", sa.Column(
        "event", sa.String(64), nullable=False, server_default="custom"
    ))
    op.add_column("message_templates", sa.Column(
        "is_active", sa.Boolean(), nullable=False, server_default=sa.true()
    ))
    op.create_index("ix_message_templates_tenant_id", "message_templates", ["tenant_id"])


def downgrade() -> None:
    op.drop_index("ix_message_templates_tenant_id", table_name="message_templates")
    op.drop_column("message_templates", "is_active")
    op.drop_column("message_templates", "event")
    op.drop_column("message_templates", "name")
    op.drop_column("message_templates", "tenant_id")
