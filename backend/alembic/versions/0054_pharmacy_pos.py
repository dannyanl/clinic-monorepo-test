"""Pharmacy POS, cash sessions, payments and returns."""
from alembic import op
import sqlalchemy as sa

revision = "0054_pharmacy_pos"
down_revision = "0053_pharmacy_mar"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("tenants") as batch_op:
        batch_op.add_column(sa.Column("pharmacy_jurisdiction_code", sa.String(8), nullable=True))
    with op.batch_alter_table("pharmacy_products") as batch_op:
        batch_op.add_column(sa.Column("retail_price", sa.Numeric(14, 4), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("retail_currency", sa.String(3), nullable=False, server_default="USD"))
        batch_op.add_column(sa.Column("retail_tax_rate", sa.Numeric(5, 2), nullable=False, server_default="0"))
        batch_op.create_check_constraint("ck_pharmacy_product_retail_price", "retail_price >= 0 AND retail_tax_rate >= 0 AND retail_tax_rate <= 100")
    op.create_table(
        "pharmacy_cash_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("session_number", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("opening_amount", sa.Numeric(14,2), nullable=False, server_default="0"),
        sa.Column("closing_amount", sa.Numeric(14,2), nullable=False, server_default="0"),
        sa.Column("opened_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("closed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("closing_notes", sa.Text()),
        sa.UniqueConstraint("tenant_id", "session_number", name="uq_pharmacy_cash_session_number"),
        sa.CheckConstraint("status IN ('open','closed')", name="ck_pharmacy_cash_session_status"),
        sa.CheckConstraint("opening_amount >= 0 AND closing_amount >= 0", name="ck_pharmacy_cash_session_amounts"),
    )
    op.create_index("ix_pharmacy_cash_sessions_tenant_id", "pharmacy_cash_sessions", ["tenant_id"])
    op.create_index("uq_pharmacy_open_cash_session", "pharmacy_cash_sessions", ["tenant_id", "warehouse_id", "currency"], unique=True, postgresql_where=sa.text("status = 'open'"), sqlite_where=sa.text("status = 'open'"))
    op.create_table(
        "pharmacy_sales",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("cash_session_id", sa.Integer(), sa.ForeignKey("pharmacy_cash_sessions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT")),
        sa.Column("sale_number", sa.String(64), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="paid"),
        sa.Column("subtotal", sa.Numeric(14,2), nullable=False),
        sa.Column("tax_total", sa.Numeric(14,2), nullable=False, server_default="0"),
        sa.Column("discount_total", sa.Numeric(14,2), nullable=False, server_default="0"),
        sa.Column("total", sa.Numeric(14,2), nullable=False),
        sa.Column("amount_paid", sa.Numeric(14,2), nullable=False),
        sa.Column("customer_name", sa.String(180)),
        sa.Column("customer_reference", sa.String(100)),
        sa.Column("notes", sa.Text()),
        sa.Column("client_request_id", sa.String(80)),
        sa.Column("cashier_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "sale_number", name="uq_pharmacy_sale_number"),
        sa.UniqueConstraint("tenant_id", "client_request_id", name="uq_pharmacy_sale_idempotency"),
        sa.CheckConstraint("subtotal >= 0 AND tax_total >= 0 AND discount_total >= 0 AND total >= 0 AND amount_paid >= 0 AND amount_paid <= total", name="ck_pharmacy_sale_amounts"),
        sa.CheckConstraint("status IN ('paid','partially_refunded','refunded','void')", name="ck_pharmacy_sale_status"),
    )
    op.create_index("ix_pharmacy_sales_tenant_id", "pharmacy_sales", ["tenant_id"])
    op.create_index("ix_pharmacy_sales_cash_session_id", "pharmacy_sales", ["cash_session_id"])
    op.create_table(
        "pharmacy_sale_lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sale_id", sa.Integer(), sa.ForeignKey("pharmacy_sales.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("pharmacy_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("pharmacy_batches.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_name", sa.String(180), nullable=False),
        sa.Column("sku", sa.String(64), nullable=False),
        sa.Column("quantity", sa.Numeric(14,3), nullable=False),
        sa.Column("returned_quantity", sa.Numeric(14,3), nullable=False, server_default="0"),
        sa.Column("unit_price", sa.Numeric(14,4), nullable=False),
        sa.Column("unit_cost", sa.Numeric(14,4), nullable=False, server_default="0"),
        sa.Column("tax_rate", sa.Numeric(5,2), nullable=False, server_default="0"),
        sa.Column("line_subtotal", sa.Numeric(14,2), nullable=False),
        sa.Column("line_cost", sa.Numeric(14,2), nullable=False, server_default="0"),
        sa.Column("line_tax", sa.Numeric(14,2), nullable=False),
        sa.Column("line_total", sa.Numeric(14,2), nullable=False),
        sa.CheckConstraint("quantity > 0 AND unit_price >= 0 AND tax_rate >= 0 AND tax_rate <= 100", name="ck_pharmacy_sale_line_values"),
        sa.CheckConstraint("returned_quantity >= 0 AND returned_quantity <= quantity", name="ck_pharmacy_sale_line_returned"),
    )
    op.create_index("ix_pharmacy_sale_lines_tenant_id", "pharmacy_sale_lines", ["tenant_id"])
    op.create_index("ix_pharmacy_sale_lines_sale_id", "pharmacy_sale_lines", ["sale_id"])
    op.create_table(
        "pharmacy_sale_payments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sale_id", sa.Integer(), sa.ForeignKey("pharmacy_sales.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("cash_session_id", sa.Integer(), sa.ForeignKey("pharmacy_cash_sessions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("amount", sa.Numeric(14,2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("method", sa.String(24), nullable=False),
        sa.Column("reference", sa.String(160)),
        sa.Column("idempotency_key", sa.String(80)),
        sa.Column("received_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("amount > 0", name="ck_pharmacy_sale_payment_positive"),
        sa.CheckConstraint("method IN ('cash','card','bank_transfer','online','other')", name="ck_pharmacy_sale_payment_method"),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_pharmacy_sale_payment_idempotency"),
    )
    op.create_index("ix_pharmacy_sale_payments_tenant_id", "pharmacy_sale_payments", ["tenant_id"])
    op.create_index("ix_pharmacy_sale_payments_sale_id", "pharmacy_sale_payments", ["sale_id"])
    op.create_table(
        "pharmacy_sale_returns",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sale_id", sa.Integer(), sa.ForeignKey("pharmacy_sales.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("return_number", sa.String(64), nullable=False),
        sa.Column("client_request_id", sa.String(80), nullable=False),
        sa.Column("refund_total", sa.Numeric(14,2), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("restocked", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("refund_method", sa.String(24), nullable=False, server_default="cash"),
        sa.Column("processed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "return_number", name="uq_pharmacy_sale_return_number"),
        sa.UniqueConstraint("tenant_id", "client_request_id", name="uq_pharmacy_sale_return_idempotency"),
        sa.CheckConstraint("refund_total > 0", name="ck_pharmacy_sale_return_positive"),
    )
    op.create_index("ix_pharmacy_sale_returns_tenant_id", "pharmacy_sale_returns", ["tenant_id"])
    op.create_index("ix_pharmacy_sale_returns_sale_id", "pharmacy_sale_returns", ["sale_id"])
    op.create_table(
        "pharmacy_sale_return_lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("return_id", sa.Integer(), sa.ForeignKey("pharmacy_sale_returns.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sale_line_id", sa.Integer(), sa.ForeignKey("pharmacy_sale_lines.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quantity", sa.Numeric(14,3), nullable=False),
        sa.Column("refund_amount", sa.Numeric(14,2), nullable=False),
    )
    op.create_index("ix_pharmacy_sale_return_lines_tenant_id", "pharmacy_sale_return_lines", ["tenant_id"])
    op.create_index("ix_pharmacy_sale_return_lines_return_id", "pharmacy_sale_return_lines", ["return_id"])
    # Record only permission rows created by this migration so downgrade never
    # deletes tenant-customized or pre-existing permissions.
    op.create_table(
        "migration_0054_pharmacy_pos_permissions",
        sa.Column("role_permission_id", sa.Integer(), primary_key=True),
    )
    op.execute(sa.text("""
        INSERT INTO role_permissions (role_id, resource, can_read, can_write, can_delete, can_export)
        SELECT cr.id, 'pharmacy_pos', TRUE, TRUE, FALSE, FALSE
        FROM clinic_roles cr
        WHERE cr.role_key = 'pharmacist'
          AND NOT EXISTS (
              SELECT 1 FROM role_permissions rp
              WHERE rp.role_id = cr.id AND rp.resource = 'pharmacy_pos'
          )
    """))
    op.execute(sa.text("""
        INSERT INTO migration_0054_pharmacy_pos_permissions (role_permission_id)
        SELECT rp.id
        FROM role_permissions rp
        JOIN clinic_roles cr ON cr.id = rp.role_id
        WHERE rp.resource = 'pharmacy_pos'
          AND cr.role_key = 'pharmacist'
          AND rp.can_read = TRUE AND rp.can_write = TRUE
          AND rp.can_delete = FALSE AND rp.can_export = FALSE
          AND NOT EXISTS (
              SELECT 1 FROM migration_0054_pharmacy_pos_permissions tracked
              WHERE tracked.role_permission_id = rp.id
          )
    """))


def downgrade():
    op.execute(sa.text("""
        DELETE FROM role_permissions
        WHERE id IN (SELECT role_permission_id FROM migration_0054_pharmacy_pos_permissions)
    """))
    op.drop_table("migration_0054_pharmacy_pos_permissions")
    with op.batch_alter_table("tenants") as batch_op:
        batch_op.drop_column("pharmacy_jurisdiction_code")
    op.drop_index("ix_pharmacy_sale_return_lines_return_id", table_name="pharmacy_sale_return_lines")
    op.drop_index("ix_pharmacy_sale_return_lines_tenant_id", table_name="pharmacy_sale_return_lines")
    op.drop_table("pharmacy_sale_return_lines")
    op.drop_index("ix_pharmacy_sale_returns_sale_id", table_name="pharmacy_sale_returns")
    op.drop_index("ix_pharmacy_sale_returns_tenant_id", table_name="pharmacy_sale_returns")
    op.drop_table("pharmacy_sale_returns")
    op.drop_index("ix_pharmacy_sale_payments_sale_id", table_name="pharmacy_sale_payments")
    op.drop_index("ix_pharmacy_sale_payments_tenant_id", table_name="pharmacy_sale_payments")
    op.drop_table("pharmacy_sale_payments")
    op.drop_index("ix_pharmacy_sale_lines_sale_id", table_name="pharmacy_sale_lines")
    op.drop_index("ix_pharmacy_sale_lines_tenant_id", table_name="pharmacy_sale_lines")
    op.drop_table("pharmacy_sale_lines")
    op.drop_index("ix_pharmacy_sales_cash_session_id", table_name="pharmacy_sales")
    op.drop_index("ix_pharmacy_sales_tenant_id", table_name="pharmacy_sales")
    op.drop_table("pharmacy_sales")
    op.drop_index("uq_pharmacy_open_cash_session", table_name="pharmacy_cash_sessions")
    op.drop_index("ix_pharmacy_cash_sessions_tenant_id", table_name="pharmacy_cash_sessions")
    op.drop_table("pharmacy_cash_sessions")
    with op.batch_alter_table("pharmacy_products") as batch_op:
        batch_op.drop_constraint("ck_pharmacy_product_retail_price", type_="check")
        batch_op.drop_column("retail_tax_rate")
        batch_op.drop_column("retail_currency")
        batch_op.drop_column("retail_price")

