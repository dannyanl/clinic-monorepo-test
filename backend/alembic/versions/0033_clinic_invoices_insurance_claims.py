"""Clinical invoices, payments and insurer claims.

Revision ID: 0033_clinic_invoices_insurance_claims
Revises: 0032_tenant_message_templates
"""
from alembic import op
import sqlalchemy as sa

revision = "0033_clinic_invoices_insurance_claims"
down_revision = "0032_tenant_message_templates"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table(
        "clinic_invoices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("appointment_id", sa.Integer(), sa.ForeignKey("appointments.id", ondelete="SET NULL")),
        sa.Column("invoice_number", sa.String(48), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("status", sa.String(24), nullable=False, server_default="issued"),
        sa.Column("subtotal", sa.Numeric(12, 2), nullable=False),
        sa.Column("tax_total", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("discount_total", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("total", sa.Numeric(12, 2), nullable=False),
        sa.Column("amount_paid", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date()),
        sa.Column("notes", sa.Text()),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", "invoice_number", name="uq_clinic_invoice_tenant_number"),
        sa.CheckConstraint("subtotal >= 0 AND tax_total >= 0 AND discount_total >= 0 AND total >= 0 AND amount_paid >= 0", name="ck_clinic_invoice_nonnegative"),
        sa.CheckConstraint("amount_paid <= total", name="ck_clinic_invoice_paid_lte_total"),
        sa.CheckConstraint("status IN ('draft','issued','partially_paid','paid','overdue','void')", name="ck_clinic_invoice_status"),
    )
    for idx, col in [("tenant_id","tenant_id"),("patient_id","patient_id"),("appointment_id","appointment_id"),("status","status")]:
        op.create_index(f"ix_clinic_invoices_{idx}", "clinic_invoices", [col])
    op.create_table(
        "clinic_invoice_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("clinic_invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("tax_rate", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("line_subtotal", sa.Numeric(12, 2), nullable=False),
        sa.Column("line_tax", sa.Numeric(12, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(12, 2), nullable=False),
        sa.CheckConstraint("quantity > 0 AND unit_price >= 0 AND tax_rate >= 0 AND tax_rate <= 100", name="ck_clinic_invoice_item_values"),
    )
    op.create_index("ix_clinic_invoice_items_invoice_id", "clinic_invoice_items", ["invoice_id"])
    op.create_table(
        "clinic_invoice_payments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("clinic_invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("method", sa.String(32), nullable=False),
        sa.Column("reference", sa.String(120)),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("received_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.CheckConstraint("amount > 0", name="ck_clinic_invoice_payment_positive"),
        sa.CheckConstraint("method IN ('cash','card','bank_transfer','insurance','online','other')", name="ck_clinic_invoice_payment_method"),
    )
    op.create_index("ix_clinic_invoice_payments_invoice_id", "clinic_invoice_payments", ["invoice_id"])
    op.create_table(
        "insurance_claims",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("clinic_invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("patient_insurance_id", sa.Integer(), sa.ForeignKey("patient_insurances.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("claim_number", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("amount_claimed", sa.Numeric(12, 2), nullable=False),
        sa.Column("amount_approved", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("payer_reference", sa.String(120)),
        sa.Column("response_notes", sa.Text()),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", "claim_number", name="uq_insurance_claim_tenant_number"),
        sa.CheckConstraint("amount_claimed > 0 AND amount_approved >= 0 AND amount_approved <= amount_claimed", name="ck_insurance_claim_amounts"),
        sa.CheckConstraint("status IN ('draft','submitted','accepted','partially_approved','rejected','paid','cancelled')", name="ck_insurance_claim_status"),
    )
    op.create_index("ix_insurance_claims_tenant_id", "insurance_claims", ["tenant_id"])
    op.create_index("ix_insurance_claims_invoice_id", "insurance_claims", ["invoice_id"])
    op.create_index("ix_insurance_claims_status", "insurance_claims", ["status"])

def downgrade() -> None:
    op.drop_index("ix_insurance_claims_status", table_name="insurance_claims")
    op.drop_index("ix_insurance_claims_invoice_id", table_name="insurance_claims")
    op.drop_index("ix_insurance_claims_tenant_id", table_name="insurance_claims")
    op.drop_table("insurance_claims")
    op.drop_index("ix_clinic_invoice_payments_invoice_id", table_name="clinic_invoice_payments")
    op.drop_table("clinic_invoice_payments")
    op.drop_index("ix_clinic_invoice_items_invoice_id", table_name="clinic_invoice_items")
    op.drop_table("clinic_invoice_items")
    for idx in ["status","appointment_id","patient_id","tenant_id"]:
        op.drop_index(f"ix_clinic_invoices_{idx}", table_name="clinic_invoices")
    op.drop_table("clinic_invoices")
