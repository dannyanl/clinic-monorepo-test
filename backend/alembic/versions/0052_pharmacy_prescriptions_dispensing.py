"""Electronic prescriptions, pharmacist validation and dispensing."""
from alembic import op
import sqlalchemy as sa

revision = "0052_pharm_rx_disp"
down_revision = "0051_pharm_inventory"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "pharmacy_prescriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("prescription_number", sa.String(64), nullable=False),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("medical_record_id", sa.Integer(), sa.ForeignKey("medical_records.id", ondelete="RESTRICT")),
        sa.Column("prescriber_id", sa.Integer(), sa.ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="issued"),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("valid_until", sa.Date()),
        sa.Column("notes", sa.Text()),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "prescription_number", name="uq_pharmacy_rx_tenant_number"),
    )
    for col in ("tenant_id", "patient_id"):
        op.create_index(f"ix_pharmacy_prescriptions_{col}", "pharmacy_prescriptions", [col])
    op.create_table(
        "pharmacy_prescription_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("prescription_id", sa.Integer(), sa.ForeignKey("pharmacy_prescriptions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("pharmacy_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("dosage", sa.String(160), nullable=False),
        sa.Column("route", sa.String(80)),
        sa.Column("frequency", sa.String(160), nullable=False),
        sa.Column("duration_days", sa.Integer()),
        sa.Column("quantity_prescribed", sa.Numeric(14,3), nullable=False),
        sa.Column("quantity_dispensed", sa.Numeric(14,3), nullable=False, server_default="0"),
        sa.Column("refills_allowed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("refills_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("instructions", sa.Text()),
        sa.CheckConstraint("quantity_prescribed > 0", name="ck_pharmacy_rx_item_quantity_positive"),
        sa.CheckConstraint("quantity_dispensed >= 0", name="ck_pharmacy_rx_item_dispensed_nonnegative"),
        sa.CheckConstraint("refills_allowed >= 0 AND refills_used >= 0 AND refills_used <= refills_allowed", name="ck_pharmacy_rx_item_refills"),
    )
    for col in ("tenant_id", "prescription_id"):
        op.create_index(f"ix_pharmacy_prescription_items_{col}", "pharmacy_prescription_items", [col])
    op.create_table(
        "pharmacy_interaction_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ingredient_pair", sa.String(512), nullable=False),
        sa.Column("ingredient_a", sa.String(255), nullable=False),
        sa.Column("ingredient_b", sa.String(255), nullable=False),
        sa.Column("severity", sa.String(24), nullable=False),
        sa.Column("clinical_note", sa.Text(), nullable=False),
        sa.Column("source_reference", sa.String(500), nullable=False),
        sa.Column("is_active", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "ingredient_pair", name="uq_pharmacy_interaction_tenant_pair"),
        sa.CheckConstraint("severity IN ('low','moderate','high','contraindicated')", name="ck_pharmacy_interaction_severity"),
    )
    op.create_index("ix_pharmacy_interaction_rules_tenant_id", "pharmacy_interaction_rules", ["tenant_id"])
    op.create_table(
        "pharmacy_prescription_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("prescription_id", sa.Integer(), sa.ForeignKey("pharmacy_prescriptions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reviewer_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("findings_json", sa.Text(), nullable=False),
        sa.Column("review_context_hash", sa.String(64), nullable=False),
        sa.Column("acknowledged_warnings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("override_note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    for col in ("tenant_id", "prescription_id"):
        op.create_index(f"ix_pharmacy_prescription_reviews_{col}", "pharmacy_prescription_reviews", [col])
    op.create_table(
        "pharmacy_dispenses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("prescription_id", sa.Integer(), sa.ForeignKey("pharmacy_prescriptions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("dispensed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(24), nullable=False, server_default="completed"),
        sa.Column("notes", sa.Text()),
        sa.Column("dispensed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    for col in ("tenant_id", "prescription_id"):
        op.create_index(f"ix_pharmacy_dispenses_{col}", "pharmacy_dispenses", [col])
    op.create_table(
        "pharmacy_dispense_lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("dispense_id", sa.Integer(), sa.ForeignKey("pharmacy_dispenses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("prescription_item_id", sa.Integer(), sa.ForeignKey("pharmacy_prescription_items.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("pharmacy_batches.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quantity", sa.Numeric(14,3), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_pharmacy_dispense_line_positive"),
    )
    for col in ("tenant_id", "dispense_id"):
        op.create_index(f"ix_pharmacy_dispense_lines_{col}", "pharmacy_dispense_lines", [col])


def downgrade():
    op.drop_table("pharmacy_dispense_lines")
    for col in ("tenant_id", "prescription_id"):
        op.drop_index(f"ix_pharmacy_dispenses_{col}", table_name="pharmacy_dispenses")
    op.drop_table("pharmacy_dispenses")
    for col in ("tenant_id", "prescription_id"):
        op.drop_index(f"ix_pharmacy_prescription_reviews_{col}", table_name="pharmacy_prescription_reviews")
    op.drop_table("pharmacy_prescription_reviews")
    op.drop_index("ix_pharmacy_interaction_rules_tenant_id", table_name="pharmacy_interaction_rules")
    op.drop_table("pharmacy_interaction_rules")
    for col in ("tenant_id", "prescription_id"):
        op.drop_index(f"ix_pharmacy_prescription_items_{col}", table_name="pharmacy_prescription_items")
    op.drop_table("pharmacy_prescription_items")
    for col in ("tenant_id", "patient_id"):
        op.drop_index(f"ix_pharmacy_prescriptions_{col}", table_name="pharmacy_prescriptions")
    op.drop_table("pharmacy_prescriptions")
