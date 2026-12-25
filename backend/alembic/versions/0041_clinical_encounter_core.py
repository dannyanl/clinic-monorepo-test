"""Create the shared clinical encounter and care coordination domain.

Revision ID: 0041_clinical_encounter_core
Revises: 0040_saas_webhook_ordering
"""
from alembic import op
import sqlalchemy as sa

revision = "0041_clinical_encounter_core"
down_revision = "0040_saas_webhook_ordering"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "clinical_encounters",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("doctor_id", sa.Integer(), sa.ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("appointment_id", sa.Integer(), sa.ForeignKey("appointments.id", ondelete="RESTRICT"), nullable=True, unique=True),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("encounter_type", sa.String(32), nullable=False, server_default="consultation"),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("chief_complaint", sa.Text()),
        sa.Column("clinical_summary", sa.Text()),
        sa.Column("assessment", sa.Text()),
        sa.Column("treatment_plan", sa.Text()),
        sa.Column("follow_up_at", sa.DateTime(timezone=True)),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_clinical_encounters_tenant_id", "clinical_encounters", ["tenant_id"])
    op.create_index("ix_clinical_encounters_patient_id", "clinical_encounters", ["patient_id"])
    op.create_index("ix_clinical_encounters_doctor_id", "clinical_encounters", ["doctor_id"])
    op.create_index("ix_clinical_encounters_tenant_patient_created", "clinical_encounters", ["tenant_id", "patient_id", "created_at"])
    op.create_index("ix_clinical_encounters_tenant_status", "clinical_encounters", ["tenant_id", "status"])

    op.create_table(
        "clinical_diagnoses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("encounter_id", sa.Integer(), sa.ForeignKey("clinical_encounters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code_system", sa.String(16), nullable=False),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("display", sa.String(255), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("clinical_status", sa.String(24), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for col in ("encounter_id", "tenant_id"):
        op.create_index(f"ix_clinical_diagnoses_{col}", "clinical_diagnoses", [col])

    op.create_table(
        "clinical_orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("encounter_id", sa.Integer(), sa.ForeignKey("clinical_encounters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("order_type", sa.String(24), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="requested"),
        sa.Column("priority", sa.String(16), nullable=False, server_default="routine"),
        sa.Column("code", sa.String(64)),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("instructions", sa.Text()),
        sa.Column("requested_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("result_summary", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for col in ("encounter_id", "tenant_id", "patient_id"):
        op.create_index(f"ix_clinical_orders_{col}", "clinical_orders", [col])

    op.create_table(
        "clinical_procedures",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("encounter_id", sa.Integer(), sa.ForeignKey("clinical_encounters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("clinical_orders.id", ondelete="SET NULL")),
        sa.Column("code", sa.String(64)),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="planned"),
        sa.Column("scheduled_at", sa.DateTime(timezone=True)),
        sa.Column("performed_at", sa.DateTime(timezone=True)),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for col in ("encounter_id", "tenant_id"):
        op.create_index(f"ix_clinical_procedures_{col}", "clinical_procedures", [col])

    op.create_table(
        "clinical_referrals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("encounter_id", sa.Integer(), sa.ForeignKey("clinical_encounters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("specialty_id", sa.Integer(), sa.ForeignKey("specialties.id", ondelete="SET NULL")),
        sa.Column("referred_to", sa.String(255)),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("urgency", sa.String(16), nullable=False, server_default="routine"),
        sa.Column("status", sa.String(24), nullable=False, server_default="requested"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for col in ("encounter_id", "tenant_id", "patient_id"):
        op.create_index(f"ix_clinical_referrals_{col}", "clinical_referrals", [col])


def downgrade() -> None:
    op.drop_table("clinical_referrals")
    op.drop_table("clinical_procedures")
    op.drop_table("clinical_orders")
    op.drop_table("clinical_diagnoses")
    op.drop_table("clinical_encounters")
