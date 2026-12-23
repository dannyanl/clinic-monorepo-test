"""Create tenant-scoped pharmacy product catalogue."""
from alembic import op
import sqlalchemy as sa

revision = "0050_pharmacy_product_catalog"
down_revision = "0049_tenant_ai_phi_optin"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "pharmacy_products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sku", sa.String(64), nullable=False),
        sa.Column("barcode", sa.String(64)),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("generic_name", sa.String(255)),
        sa.Column("active_ingredient", sa.String(255)),
        sa.Column("strength", sa.String(120)),
        sa.Column("dosage_form", sa.String(120)),
        sa.Column("route", sa.String(80)),
        sa.Column("presentation", sa.String(160)),
        sa.Column("unit_of_measure", sa.String(40), nullable=False, server_default="unit"),
        sa.Column("manufacturer", sa.String(180)),
        sa.Column("marketing_authorization_holder", sa.String(180)),
        sa.Column("therapeutic_class", sa.String(120)),
        sa.Column("product_kind", sa.String(32), nullable=False, server_default="medication"),
        sa.Column("sale_condition", sa.String(32), nullable=False, server_default="prescription"),
        sa.Column("jurisdiction_code", sa.String(8), nullable=False, server_default="GLOBAL"),
        sa.Column("regulatory_code", sa.String(120)),
        sa.Column("storage_conditions", sa.Text()),
        sa.Column("requires_prescription", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("controlled_substance", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("antibiotic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("biologic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("medical_device_class", sa.String(40)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "sku", name="uq_pharmacy_product_tenant_sku"),
        sa.UniqueConstraint("tenant_id", "barcode", name="uq_pharmacy_product_tenant_barcode"),
    )
    op.create_index("ix_pharmacy_products_tenant_id", "pharmacy_products", ["tenant_id"])


def downgrade():
    op.drop_index("ix_pharmacy_products_tenant_id", table_name="pharmacy_products")
    op.drop_table("pharmacy_products")
