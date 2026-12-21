"""Add emergency triage queue, reassessments, treatment and disposition."""
from alembic import op
import sqlalchemy as sa

revision = "0045_emergency_workflow"
down_revision = "0044_inpatient_workflow"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "emergency_visits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("encounter_id", sa.Integer(), sa.ForeignKey("clinical_encounters.id", ondelete="RESTRICT"), nullable=False, unique=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("triage_system", sa.String(80), nullable=False),
        sa.Column("acuity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="waiting"),
        sa.Column("chief_complaint", sa.Text(), nullable=False),
        sa.Column("triage_notes", sa.Text()),
        sa.Column("arrival_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("triaged_at", sa.DateTime(timezone=True)),
        sa.Column("triaged_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("assigned_doctor_id", sa.Integer(), sa.ForeignKey("doctors.id", ondelete="SET NULL")),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("disposition", sa.String(24)),
        sa.Column("disposition_notes", sa.Text()),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("closed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("acuity BETWEEN 1 AND 5", name="ck_emergency_visit_acuity"),
        sa.CheckConstraint("status IN ('waiting','in_treatment','observation','resolved')", name="ck_emergency_visit_status"),
        sa.CheckConstraint("disposition IS NULL OR disposition IN ('home','admitted','surgery','transferred','left_without_being_seen')", name="ck_emergency_visit_disposition"),
    )
    op.create_index("ix_emergency_visits_tenant_id", "emergency_visits", ["tenant_id"])
    op.create_index("ix_emergency_visits_patient_id", "emergency_visits", ["patient_id"])
    op.create_index("ix_emergency_visits_tenant_queue", "emergency_visits", ["tenant_id", "status", "acuity", "arrival_at"])
    op.create_index("ix_emergency_visits_tenant_patient", "emergency_visits", ["tenant_id", "patient_id"])
    op.create_table(
        "emergency_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("visit_id", sa.Integer(), sa.ForeignKey("emergency_visits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("acuity", sa.Integer()),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("acuity IS NULL OR acuity BETWEEN 1 AND 5", name="ck_emergency_event_acuity"),
        sa.CheckConstraint("event_type IN ('triage','reassessment','treatment','observation','handoff','disposition')", name="ck_emergency_event_type"),
    )
    op.create_index("ix_emergency_events_tenant_id", "emergency_events", ["tenant_id"])
    op.create_index("ix_emergency_events_visit_id", "emergency_events", ["visit_id"])
    op.create_index("ix_emergency_events_visit_time", "emergency_events", ["tenant_id", "visit_id", "occurred_at"])


def downgrade():
    op.drop_index("ix_emergency_events_visit_time", table_name="emergency_events")
    op.drop_index("ix_emergency_events_visit_id", table_name="emergency_events")
    op.drop_index("ix_emergency_events_tenant_id", table_name="emergency_events")
    op.drop_table("emergency_events")
    op.drop_index("ix_emergency_visits_tenant_patient", table_name="emergency_visits")
    op.drop_index("ix_emergency_visits_tenant_queue", table_name="emergency_visits")
    op.drop_index("ix_emergency_visits_patient_id", table_name="emergency_visits")
    op.drop_index("ix_emergency_visits_tenant_id", table_name="emergency_visits")
    op.drop_table("emergency_visits")
