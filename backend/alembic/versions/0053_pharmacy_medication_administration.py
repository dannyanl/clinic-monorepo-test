"""Medication administration record for emergency, surgery and inpatient care."""
from alembic import op
import sqlalchemy as sa

revision = "0053_pharmacy_mar"
down_revision = "0052_pharm_rx_disp"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "pharmacy_medication_administrations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("prescription_id", sa.Integer(), sa.ForeignKey("pharmacy_prescriptions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("prescription_item_id", sa.Integer(), sa.ForeignKey("pharmacy_prescription_items.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("inpatient_admission_id", sa.Integer(), sa.ForeignKey("inpatient_admissions.id", ondelete="RESTRICT")),
        sa.Column("emergency_visit_id", sa.Integer(), sa.ForeignKey("emergency_visits.id", ondelete="RESTRICT")),
        sa.Column("surgical_case_id", sa.Integer(), sa.ForeignKey("surgical_cases.id", ondelete="RESTRICT")),
        sa.Column("dispense_line_id", sa.Integer(), sa.ForeignKey("pharmacy_dispense_lines.id", ondelete="RESTRICT")),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("administered_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("dose", sa.String(160), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("route", sa.String(80)),
        sa.Column("administration_site", sa.String(120)),
        sa.Column("reason", sa.Text()),
        sa.Column("notes", sa.Text()),
        sa.Column("recorded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("witness_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("client_request_id", sa.String(80)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity > 0", name="ck_pharmacy_mar_quantity_positive"),
        sa.CheckConstraint("status IN ('administered','held','refused','omitted','not_given')", name="ck_pharmacy_mar_status"),
        sa.CheckConstraint("(CASE WHEN inpatient_admission_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN emergency_visit_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN surgical_case_id IS NOT NULL THEN 1 ELSE 0 END) <= 1", name="ck_pharmacy_mar_single_context"),
        sa.CheckConstraint("(status = 'administered' AND administered_at IS NOT NULL) OR (status <> 'administered' AND administered_at IS NULL)", name="ck_pharmacy_mar_administered_time"),
        sa.UniqueConstraint("tenant_id", "client_request_id", name="uq_pharmacy_mar_idempotency"),
    )
    op.create_index("ix_pharmacy_medication_administrations_tenant_id", "pharmacy_medication_administrations", ["tenant_id"])
    op.create_index("ix_pharmacy_mar_tenant_patient_time", "pharmacy_medication_administrations", ["tenant_id", "patient_id", "scheduled_for"])
    op.create_index("ix_pharmacy_mar_tenant_prescription_item", "pharmacy_medication_administrations", ["tenant_id", "prescription_item_id"])


def downgrade():
    op.drop_index("ix_pharmacy_mar_tenant_prescription_item", table_name="pharmacy_medication_administrations")
    op.drop_index("ix_pharmacy_mar_tenant_patient_time", table_name="pharmacy_medication_administrations")
    op.drop_index("ix_pharmacy_medication_administrations_tenant_id", table_name="pharmacy_medication_administrations")
    op.drop_table("pharmacy_medication_administrations")
