"""Add inpatient wards, bed management, admissions, transfers and nursing notes."""
from alembic import op
import sqlalchemy as sa

revision = "0044_inpatient_workflow"
down_revision = "0043_surgical_workflow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inpatient_units",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id", ondelete="SET NULL")),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("unit_type", sa.String(24), nullable=False, server_default="general"),
        sa.Column("description", sa.String(500)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("unit_type IN ('general','icu','step_down','pediatric','maternity','emergency','other')", name="ck_inpatient_unit_type"),
    )
    op.create_index("uq_inpatient_unit_tenant_name", "inpatient_units", ["tenant_id", "name"], unique=True)
    op.create_index("ix_inpatient_units_tenant_id", "inpatient_units", ["tenant_id"])

    op.create_table(
        "inpatient_beds",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("unit_id", sa.Integer(), sa.ForeignKey("inpatient_units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("bed_label", sa.String(40), nullable=False),
        sa.Column("bed_type", sa.String(24), nullable=False, server_default="standard"),
        sa.Column("status", sa.String(20), nullable=False, server_default="available"),
        sa.Column("notes", sa.String(500)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("bed_type IN ('standard','isolation','icu','pediatric','maternity','other')", name="ck_inpatient_bed_type"),
        sa.CheckConstraint("status IN ('available','maintenance','blocked')", name="ck_inpatient_bed_status"),
    )
    op.create_index("uq_inpatient_bed_tenant_label", "inpatient_beds", ["tenant_id", "unit_id", "bed_label"], unique=True)
    op.create_index("ix_inpatient_beds_tenant_id", "inpatient_beds", ["tenant_id"])
    op.create_index("ix_inpatient_beds_unit_id", "inpatient_beds", ["unit_id"])

    op.create_table(
        "inpatient_admissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("encounter_id", sa.Integer(), sa.ForeignKey("clinical_encounters.id", ondelete="RESTRICT"), nullable=False, unique=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("attending_doctor_id", sa.Integer(), sa.ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("current_bed_id", sa.Integer(), sa.ForeignKey("inpatient_beds.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("admission_reason", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(16), nullable=False, server_default="routine"),
        sa.Column("status", sa.String(20), nullable=False, server_default="admitted"),
        sa.Column("admitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("discharge_summary", sa.Text()),
        sa.Column("discharge_condition", sa.String(40)),
        sa.Column("discharge_instructions", sa.Text()),
        sa.Column("discharged_at", sa.DateTime(timezone=True)),
        sa.Column("discharged_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("priority IN ('routine','urgent','stat')", name="ck_inpatient_admission_priority"),
        sa.CheckConstraint("status IN ('admitted','discharged')", name="ck_inpatient_admission_status"),
    )
    op.create_index("ix_inpatient_admissions_tenant_id", "inpatient_admissions", ["tenant_id"])
    op.create_index("ix_inpatient_admissions_tenant_status", "inpatient_admissions", ["tenant_id", "status"])
    op.create_index("ix_inpatient_admissions_tenant_patient", "inpatient_admissions", ["tenant_id", "patient_id"])
    op.create_index("ix_inpatient_admissions_tenant_bed_status", "inpatient_admissions", ["tenant_id", "current_bed_id", "status"])
    op.create_index(
        "uq_inpatient_one_active_admission_per_patient", "inpatient_admissions",
        ["tenant_id", "patient_id"], unique=True,
        postgresql_where=sa.text("status = 'admitted'"),
        sqlite_where=sa.text("status = 'admitted'"),
    )

    op.create_table(
        "inpatient_transfers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("admission_id", sa.Integer(), sa.ForeignKey("inpatient_admissions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_bed_id", sa.Integer(), sa.ForeignKey("inpatient_beds.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("to_bed_id", sa.Integer(), sa.ForeignKey("inpatient_beds.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("transferred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("transferred_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_inpatient_transfers_tenant_id", "inpatient_transfers", ["tenant_id"])
    op.create_index("ix_inpatient_transfers_admission_id", "inpatient_transfers", ["admission_id"])

    op.create_table(
        "nursing_notes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("admission_id", sa.Integer(), sa.ForeignKey("inpatient_admissions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("note_type", sa.String(24), nullable=False, server_default="progress"),
        sa.Column("shift", sa.String(16)),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("observations", sa.Text()),
        sa.Column("pain_score", sa.Integer()),
        sa.Column("recorded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("note_type IN ('admission','progress','medication','handover','incident','other')", name="ck_nursing_note_type"),
        sa.CheckConstraint("pain_score IS NULL OR pain_score BETWEEN 0 AND 10", name="ck_nursing_note_pain"),
    )
    op.create_index("ix_nursing_notes_tenant_id", "nursing_notes", ["tenant_id"])
    op.create_index("ix_nursing_notes_admission_id", "nursing_notes", ["admission_id"])
    op.create_index("ix_nursing_notes_tenant_admission_time", "nursing_notes", ["tenant_id", "admission_id", "recorded_at"])


def downgrade() -> None:
    op.drop_index("ix_nursing_notes_tenant_admission_time", table_name="nursing_notes")
    op.drop_index("ix_nursing_notes_admission_id", table_name="nursing_notes")
    op.drop_index("ix_nursing_notes_tenant_id", table_name="nursing_notes")
    op.drop_table("nursing_notes")
    op.drop_index("ix_inpatient_transfers_admission_id", table_name="inpatient_transfers")
    op.drop_index("ix_inpatient_transfers_tenant_id", table_name="inpatient_transfers")
    op.drop_table("inpatient_transfers")
    op.drop_index("uq_inpatient_one_active_admission_per_patient", table_name="inpatient_admissions")
    op.drop_index("ix_inpatient_admissions_tenant_bed_status", table_name="inpatient_admissions")
    op.drop_index("ix_inpatient_admissions_tenant_patient", table_name="inpatient_admissions")
    op.drop_index("ix_inpatient_admissions_tenant_status", table_name="inpatient_admissions")
    op.drop_index("ix_inpatient_admissions_tenant_id", table_name="inpatient_admissions")
    op.drop_table("inpatient_admissions")
    op.drop_index("ix_inpatient_beds_unit_id", table_name="inpatient_beds")
    op.drop_index("ix_inpatient_beds_tenant_id", table_name="inpatient_beds")
    op.drop_index("uq_inpatient_bed_tenant_label", table_name="inpatient_beds")
    op.drop_table("inpatient_beds")
    op.drop_index("ix_inpatient_units_tenant_id", table_name="inpatient_units")
    op.drop_index("uq_inpatient_unit_tenant_name", table_name="inpatient_units")
    op.drop_table("inpatient_units")
