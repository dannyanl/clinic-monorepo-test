"""Tenant-scoped clinic service catalog.

Revision ID: 0035_clinic_service_catalog
Revises: 0034_platform_admin
"""
from alembic import op
import sqlalchemy as sa

revision = "0035_clinic_service_catalog"
down_revision = "0034_platform_admin"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "clinic_services",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("category", sa.String(80), nullable=False, server_default="general"),
        sa.Column("duration_minutes", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("price", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(8), nullable=False, server_default="USD"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("duration_minutes BETWEEN 5 AND 1440", name="ck_clinic_service_duration"),
        sa.CheckConstraint("price >= 0", name="ck_clinic_service_price"),
    )
    op.create_index("ix_clinic_services_tenant_id", "clinic_services", ["tenant_id"])
    op.create_index("ix_clinic_services_tenant_active", "clinic_services", ["tenant_id", "is_active"])


def downgrade() -> None:
    op.drop_index("ix_clinic_services_tenant_active", table_name="clinic_services")
    op.drop_index("ix_clinic_services_tenant_id", table_name="clinic_services")
    op.drop_table("clinic_services")
