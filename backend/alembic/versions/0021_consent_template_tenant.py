"""Bind newly created consent templates to their owning clinic.

Revision ID: 0021_consent_template_tenant
Revises: 0020_totp_replay_guard
"""
from alembic import op
import sqlalchemy as sa


revision = "0021_consent_template_tenant"
down_revision = "0020_totp_replay_guard"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "consent_templates",
        sa.Column("tenant_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_consent_templates_tenant_id_tenants",
        "consent_templates",
        "tenants",
        ["tenant_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(
        "ix_consent_templates_tenant_id",
        "consent_templates",
        ["tenant_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_consent_templates_tenant_id", table_name="consent_templates")
    op.drop_constraint(
        "fk_consent_templates_tenant_id_tenants",
        "consent_templates",
        type_="foreignkey",
    )
    op.drop_column("consent_templates", "tenant_id")
