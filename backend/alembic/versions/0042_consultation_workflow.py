"""Add consultation documentation, vitals and controlled closure.

Revision ID: 0042_consultation_workflow
Revises: 0041_clinical_encounter_core
"""
from alembic import op
import sqlalchemy as sa

revision = "0042_consultation_workflow"
down_revision = "0041_clinical_encounter_core"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name in (
        "history_present_illness", "medical_history", "surgical_history",
        "family_history", "medication_history", "physical_exam",
        "patient_instructions", "follow_up_plan",
    ):
        op.add_column("clinical_encounters", sa.Column(name, sa.Text(), nullable=True))
    op.add_column("clinical_encounters", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "clinical_encounters",
        sa.Column("closed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_table(
        "clinical_vitals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("encounter_id", sa.Integer(), sa.ForeignKey("clinical_encounters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("systolic_bp", sa.Integer(), nullable=True),
        sa.Column("diastolic_bp", sa.Integer(), nullable=True),
        sa.Column("heart_rate", sa.Integer(), nullable=True),
        sa.Column("respiratory_rate", sa.Integer(), nullable=True),
        sa.Column("temperature_c", sa.Numeric(5, 2), nullable=True),
        sa.Column("oxygen_saturation", sa.Numeric(5, 2), nullable=True),
        sa.Column("weight_kg", sa.Numeric(6, 2), nullable=True),
        sa.Column("height_cm", sa.Numeric(6, 2), nullable=True),
        sa.Column("pain_score", sa.Integer(), nullable=True),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("recorded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("(systolic_bp IS NULL) = (diastolic_bp IS NULL)", name="ck_clinical_vitals_bp_pair"),
        sa.CheckConstraint("pain_score IS NULL OR pain_score BETWEEN 0 AND 10", name="ck_clinical_vitals_pain"),
        sa.CheckConstraint("oxygen_saturation IS NULL OR oxygen_saturation BETWEEN 50 AND 100", name="ck_clinical_vitals_spo2"),
    )
    op.create_index("ix_clinical_vitals_encounter_id", "clinical_vitals", ["encounter_id"])
    op.create_index("ix_clinical_vitals_tenant_id", "clinical_vitals", ["tenant_id"])
    op.create_index("ix_clinical_vitals_tenant_encounter", "clinical_vitals", ["tenant_id", "encounter_id"])


def downgrade() -> None:
    op.drop_index("ix_clinical_vitals_tenant_encounter", table_name="clinical_vitals")
    op.drop_index("ix_clinical_vitals_tenant_id", table_name="clinical_vitals")
    op.drop_index("ix_clinical_vitals_encounter_id", table_name="clinical_vitals")
    op.drop_table("clinical_vitals")
    op.drop_column("clinical_encounters", "closed_by_id")
    op.drop_column("clinical_encounters", "closed_at")
    for name in (
        "follow_up_plan", "patient_instructions", "physical_exam",
        "medication_history", "family_history", "surgical_history",
        "medical_history", "history_present_illness",
    ):
        op.drop_column("clinical_encounters", name)
