"""Add privacy request review metadata and clinic retention policies.

Revision ID: 0038_privacy_rights_retention
Revises: 0037_clinical_appt_links
"""
from alembic import op
import sqlalchemy as sa


revision = "0038_privacy_rights_retention"
down_revision = "0037_clinical_appt_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("data_export_requests", sa.Column("requested_changes", sa.JSON(), nullable=True))
    op.add_column("data_export_requests", sa.Column("decision_notes", sa.Text(), nullable=True))
    op.add_column("data_export_requests", sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True))
    op.add_column("data_export_requests", sa.Column("reviewed_at", sa.DateTime(), nullable=True))
    op.create_foreign_key(
        "fk_data_export_requests_reviewed_by_user",
        "data_export_requests", "users",
        ["reviewed_by_user_id"], ["id"], ondelete="SET NULL",
    )

    op.create_table(
        "data_retention_policies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("legal_hold", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", "category", name="uq_data_retention_tenant_category"),
        sa.CheckConstraint(
            "retention_days >= 1 AND retention_days <= 36500",
            name="ck_data_retention_days_range",
        ),
    )
    op.create_index(
        "ix_data_retention_policies_tenant_id",
        "data_retention_policies", ["tenant_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_data_retention_policies_tenant_id", table_name="data_retention_policies")
    op.drop_table("data_retention_policies")
    op.drop_constraint(
        "fk_data_export_requests_reviewed_by_user",
        "data_export_requests",
        type_="foreignkey",
    )
    op.drop_column("data_export_requests", "reviewed_at")
    op.drop_column("data_export_requests", "reviewed_by_user_id")
    op.drop_column("data_export_requests", "decision_notes")
    op.drop_column("data_export_requests", "requested_changes")
