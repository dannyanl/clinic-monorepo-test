"""Add batch inventory, suppliers, purchasing and warehouse transfers."""
from alembic import op
import sqlalchemy as sa

revision = "0051_pharmacy_inventory_procurement"
down_revision = "0050_pharmacy_product_catalog"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("pharmacy_warehouses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False), sa.Column("name", sa.String(160), nullable=False),
        sa.Column("location", sa.String(255)), sa.Column("is_active", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "code", name="uq_pharmacy_warehouse_tenant_code"))
    op.create_index("ix_pharmacy_warehouses_tenant_id", "pharmacy_warehouses", ["tenant_id"])
    op.create_table("pharmacy_suppliers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False), sa.Column("name", sa.String(180), nullable=False),
        sa.Column("tax_id", sa.String(80)), sa.Column("contact_name", sa.String(120)),
        sa.Column("email", sa.String(255)), sa.Column("phone", sa.String(80)), sa.Column("address", sa.Text()),
        sa.Column("is_active", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "code", name="uq_pharmacy_supplier_tenant_code"))
    op.create_index("ix_pharmacy_suppliers_tenant_id", "pharmacy_suppliers", ["tenant_id"])
    op.create_table("pharmacy_batches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("pharmacy_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("batch_number", sa.String(100), nullable=False), sa.Column("manufactured_on", sa.Date()),
        sa.Column("expires_on", sa.Date(), nullable=False), sa.Column("quantity", sa.Numeric(14,3), nullable=False, server_default="0"),
        sa.Column("unit_cost", sa.Numeric(14,4), nullable=False, server_default="0"),
        sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("pharmacy_suppliers.id", ondelete="SET NULL")),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "warehouse_id", "product_id", "batch_number", name="uq_pharmacy_batch_identity"),
        sa.CheckConstraint("quantity >= 0", name="ck_pharmacy_batch_nonnegative"),
        sa.CheckConstraint("unit_cost >= 0", name="ck_pharmacy_batch_cost_nonnegative"))
    for col in ("tenant_id", "product_id", "warehouse_id", "expires_on"):
        op.create_index(f"ix_pharmacy_batches_{col}", "pharmacy_batches", [col])
    op.create_table("pharmacy_stock_movements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("pharmacy_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("pharmacy_batches.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quantity_delta", sa.Numeric(14,3), nullable=False), sa.Column("movement_type", sa.String(32), nullable=False),
        sa.Column("reference_type", sa.String(32)), sa.Column("reference_id", sa.Integer()),
        sa.Column("reason", sa.String(255)), sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity_delta != 0", name="ck_pharmacy_movement_nonzero"))
    for col in ("tenant_id", "product_id", "batch_id", "warehouse_id"):
        op.create_index(f"ix_pharmacy_stock_movements_{col}", "pharmacy_stock_movements", [col])
    op.create_table("pharmacy_purchase_orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("pharmacy_suppliers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("order_number", sa.String(60), nullable=False), sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("notes", sa.Text()), sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("received_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("tenant_id", "order_number", name="uq_pharmacy_po_tenant_number"))
    op.create_index("ix_pharmacy_purchase_orders_tenant_id", "pharmacy_purchase_orders", ["tenant_id"])
    op.create_table("pharmacy_purchase_order_lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("purchase_order_id", sa.Integer(), sa.ForeignKey("pharmacy_purchase_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("pharmacy_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ordered_quantity", sa.Numeric(14,3), nullable=False),
        sa.Column("received_quantity", sa.Numeric(14,3), nullable=False, server_default="0"),
        sa.Column("unit_cost", sa.Numeric(14,4), nullable=False),
        sa.CheckConstraint("ordered_quantity > 0", name="ck_pharmacy_po_line_ordered_positive"),
        sa.CheckConstraint("received_quantity >= 0 AND received_quantity <= ordered_quantity", name="ck_pharmacy_po_line_received_range"),
        sa.CheckConstraint("unit_cost >= 0", name="ck_pharmacy_po_line_cost_nonnegative"))
    op.create_index("ix_pharmacy_purchase_order_lines_tenant_id", "pharmacy_purchase_order_lines", ["tenant_id"])
    op.create_index("ix_pharmacy_purchase_order_lines_purchase_order_id", "pharmacy_purchase_order_lines", ["purchase_order_id"])
    op.create_table("pharmacy_transfers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("transfer_number", sa.String(60), nullable=False),
        sa.Column("source_warehouse_id", sa.Integer(), sa.ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("destination_warehouse_id", sa.Integer(), sa.ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"), sa.Column("notes", sa.Text()),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("tenant_id", "transfer_number", name="uq_pharmacy_transfer_tenant_number"))
    op.create_index("ix_pharmacy_transfers_tenant_id", "pharmacy_transfers", ["tenant_id"])
    op.create_table("pharmacy_transfer_lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("transfer_id", sa.Integer(), sa.ForeignKey("pharmacy_transfers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("pharmacy_batches.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quantity", sa.Numeric(14,3), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_pharmacy_transfer_line_positive"))
    op.create_index("ix_pharmacy_transfer_lines_tenant_id", "pharmacy_transfer_lines", ["tenant_id"])
    op.create_index("ix_pharmacy_transfer_lines_transfer_id", "pharmacy_transfer_lines", ["transfer_id"])


def downgrade():
    op.drop_table("pharmacy_transfer_lines")
    op.drop_index("ix_pharmacy_transfers_tenant_id", table_name="pharmacy_transfers")
    op.drop_table("pharmacy_transfers")
    op.drop_index("ix_pharmacy_purchase_order_lines_purchase_order_id", table_name="pharmacy_purchase_order_lines")
    op.drop_index("ix_pharmacy_purchase_order_lines_tenant_id", table_name="pharmacy_purchase_order_lines")
    op.drop_table("pharmacy_purchase_order_lines")
    op.drop_index("ix_pharmacy_purchase_orders_tenant_id", table_name="pharmacy_purchase_orders")
    op.drop_table("pharmacy_purchase_orders")
    for col in ("tenant_id", "product_id", "batch_id", "warehouse_id"):
        op.drop_index(f"ix_pharmacy_stock_movements_{col}", table_name="pharmacy_stock_movements")
    op.drop_table("pharmacy_stock_movements")
    for col in ("tenant_id", "product_id", "warehouse_id", "expires_on"):
        op.drop_index(f"ix_pharmacy_batches_{col}", table_name="pharmacy_batches")
    op.drop_table("pharmacy_batches")
    op.drop_index("ix_pharmacy_suppliers_tenant_id", table_name="pharmacy_suppliers")
    op.drop_table("pharmacy_suppliers")
    op.drop_index("ix_pharmacy_warehouses_tenant_id", table_name="pharmacy_warehouses")
    op.drop_table("pharmacy_warehouses")
