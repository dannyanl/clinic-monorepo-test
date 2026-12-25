"""Add tenant-scoped surgical scheduling, operative records and recovery."""
from alembic import op
import sqlalchemy as sa

revision = "0043_surgical_workflow"
down_revision = "0042_consultation_workflow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "surgical_cases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("encounter_id", sa.Integer(), sa.ForeignKey("clinical_encounters.id", ondelete="RESTRICT"), nullable=False, unique=True),
        sa.Column("appointment_id", sa.Integer(), sa.ForeignKey("appointments.id", ondelete="RESTRICT")),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("surgeon_id", sa.Integer(), sa.ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("anesthetist_id", sa.Integer(), sa.ForeignKey("doctors.id", ondelete="RESTRICT")),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id", ondelete="SET NULL")),
        sa.Column("operating_room", sa.String(120), nullable=False),
        sa.Column("procedure_name", sa.String(255), nullable=False),
        sa.Column("procedure_code", sa.String(64)),
        sa.Column("diagnosis", sa.Text(), nullable=False),
        sa.Column("urgency", sa.String(16), nullable=False, server_default="elective"),
        sa.Column("status", sa.String(24), nullable=False, server_default="planned"),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("estimated_duration_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("preoperative_assessment", sa.Text()),
        sa.Column("asa_class", sa.Integer()),
        sa.Column("fasting_confirmed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("allergies_reviewed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("identity_site_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("consent_confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("consent_confirmed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("anesthesia_type", sa.String(80)),
        sa.Column("anesthesia_notes", sa.Text()),
        sa.Column("planned_start_at", sa.DateTime(timezone=True)),
        sa.Column("incision_at", sa.DateTime(timezone=True)),
        sa.Column("closure_at", sa.DateTime(timezone=True)),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("operative_findings", sa.Text()),
        sa.Column("operative_report", sa.Text()),
        sa.Column("complications", sa.Text()),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("asa_class IS NULL OR asa_class BETWEEN 1 AND 6", name="ck_surgical_case_asa"),
        sa.CheckConstraint("estimated_duration_minutes BETWEEN 5 AND 1440", name="ck_surgical_case_duration"),
    )
    op.create_index("ix_surgical_cases_tenant_id", "surgical_cases", ["tenant_id"])
    op.create_index("ix_surgical_cases_tenant_schedule", "surgical_cases", ["tenant_id", "scheduled_at"])
    op.create_index("ix_surgical_cases_tenant_status", "surgical_cases", ["tenant_id", "status"])
    op.create_index("ix_surgical_cases_tenant_patient", "surgical_cases", ["tenant_id", "patient_id"])

    op.create_table(
        "surgical_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("surgical_case_id", sa.Integer(), sa.ForeignKey("surgical_cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_surgical_events_tenant_id", "surgical_events", ["tenant_id"])
    op.create_index("ix_surgical_events_surgical_case_id", "surgical_events", ["surgical_case_id"])

    op.create_table(
        "surgical_materials",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("surgical_case_id", sa.Integer(), sa.ForeignKey("surgical_cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_name", sa.String(180), nullable=False),
        sa.Column("quantity", sa.Numeric(10, 3), nullable=False),
        sa.Column("unit", sa.String(24), nullable=False, server_default="unit"),
        sa.Column("lot_number", sa.String(100)),
        sa.Column("serial_number", sa.String(100)),
        sa.Column("notes", sa.String(500)),
        sa.Column("recorded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_surgical_material_quantity"),
    )
    op.create_index("ix_surgical_materials_tenant_id", "surgical_materials", ["tenant_id"])
    op.create_index("ix_surgical_materials_surgical_case_id", "surgical_materials", ["surgical_case_id"])

    op.create_table(
        "surgical_recoveries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("surgical_case_id", sa.Integer(), sa.ForeignKey("surgical_cases.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("consciousness", sa.String(80)),
        sa.Column("airway_status", sa.String(80)),
        sa.Column("pain_score", sa.Integer()),
        sa.Column("nausea_present", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("vital_signs_summary", sa.Text()),
        sa.Column("recovery_notes", sa.Text()),
        sa.Column("discharge_ready", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("recorded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("pain_score IS NULL OR pain_score BETWEEN 0 AND 10", name="ck_surgical_recovery_pain"),
    )
    op.create_index("ix_surgical_recoveries_tenant_id", "surgical_recoveries", ["tenant_id"])


def downgrade() -> None:
    op.drop_index("ix_surgical_recoveries_tenant_id", table_name="surgical_recoveries")
    op.drop_table("surgical_recoveries")
    op.drop_index("ix_surgical_materials_surgical_case_id", table_name="surgical_materials")
    op.drop_index("ix_surgical_materials_tenant_id", table_name="surgical_materials")
    op.drop_table("surgical_materials")
    op.drop_index("ix_surgical_events_surgical_case_id", table_name="surgical_events")
    op.drop_index("ix_surgical_events_tenant_id", table_name="surgical_events")
    op.drop_table("surgical_events")
    op.drop_index("ix_surgical_cases_tenant_patient", table_name="surgical_cases")
    op.drop_index("ix_surgical_cases_tenant_status", table_name="surgical_cases")
    op.drop_index("ix_surgical_cases_tenant_schedule", table_name="surgical_cases")
    op.drop_index("ix_surgical_cases_tenant_id", table_name="surgical_cases")
    op.drop_table("surgical_cases")
