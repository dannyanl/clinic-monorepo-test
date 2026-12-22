"""Add tenant-scoped imaging studies, reports, audit events and private attachments."""
from alembic import op
import sqlalchemy as sa

revision = "0047_imaging_radiology_workflow"
down_revision = "0046_laboratory_workflow"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "imaging_modalities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", "code", name="uq_imaging_modality_tenant_code"),
    )
    op.create_index("ix_imaging_modalities_tenant_id", "imaging_modalities", ["tenant_id"])

    op.create_table(
        "imaging_studies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("encounter_id", sa.Integer(), sa.ForeignKey("clinical_encounters.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("clinical_order_id", sa.Integer(), sa.ForeignKey("clinical_orders.id", ondelete="SET NULL"), unique=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("modality_id", sa.Integer(), sa.ForeignKey("imaging_modalities.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("study_name", sa.String(255), nullable=False),
        sa.Column("body_site", sa.String(120), nullable=False),
        sa.Column("laterality", sa.String(16)),
        sa.Column("priority", sa.String(16), nullable=False, server_default="routine"),
        sa.Column("status", sa.String(24), nullable=False, server_default="requested"),
        sa.Column("instructions", sa.Text()),
        sa.Column("scheduled_at", sa.DateTime(timezone=True)),
        sa.Column("room", sa.String(120)),
        sa.Column("estimated_duration_minutes", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("performed_at", sa.DateTime(timezone=True)),
        sa.Column("performed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("requested_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("priority IN ('routine','urgent','stat')", name="ck_imaging_study_priority"),
        sa.CheckConstraint("status IN ('requested','scheduled','in_progress','performed','reported','cancelled')", name="ck_imaging_study_status"),
        sa.CheckConstraint("laterality IS NULL OR laterality IN ('left','right','bilateral','not_applicable')", name="ck_imaging_study_laterality"),
        sa.CheckConstraint("estimated_duration_minutes BETWEEN 5 AND 720", name="ck_imaging_study_duration"),
    )
    op.create_index("ix_imaging_studies_tenant_id", "imaging_studies", ["tenant_id"])
    op.create_index("ix_imaging_studies_encounter_id", "imaging_studies", ["encounter_id"])
    op.create_index("ix_imaging_studies_patient_id", "imaging_studies", ["patient_id"])
    op.create_index("ix_imaging_studies_modality_id", "imaging_studies", ["modality_id"])
    op.create_index("ix_imaging_studies_tenant_status_schedule", "imaging_studies", ["tenant_id", "status", "scheduled_at"])
    op.create_index("ix_imaging_studies_tenant_patient", "imaging_studies", ["tenant_id", "patient_id"])

    op.create_table(
        "imaging_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("study_id", sa.Integer(), sa.ForeignKey("imaging_studies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("findings", sa.Text(), nullable=False),
        sa.Column("impression", sa.Text(), nullable=False),
        sa.Column("recommendations", sa.Text()),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("amendment_reason", sa.Text()),
        sa.Column("amended_from_id", sa.Integer(), sa.ForeignKey("imaging_reports.id", ondelete="RESTRICT")),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("signed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("signed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('draft','final','superseded')", name="ck_imaging_report_status"),
    )
    op.create_index("ix_imaging_reports_tenant_id", "imaging_reports", ["tenant_id"])
    op.create_index("ix_imaging_reports_study_id", "imaging_reports", ["study_id"])
    op.create_index("ix_imaging_reports_tenant_study_created", "imaging_reports", ["tenant_id", "study_id", "created_at"])

    op.create_table(
        "imaging_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("study_id", sa.Integer(), sa.ForeignKey("imaging_studies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_imaging_events_tenant_id", "imaging_events", ["tenant_id"])
    op.create_index("ix_imaging_events_study_id", "imaging_events", ["study_id"])

    op.create_table(
        "imaging_attachments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("study_id", sa.Integer(), sa.ForeignKey("imaging_studies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("uploaded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_imaging_attachments_tenant_id", "imaging_attachments", ["tenant_id"])
    op.create_index("ix_imaging_attachments_study_id", "imaging_attachments", ["study_id"])


    # Existing tenant-defined staff roles receive only the minimum imaging permissions
    # required for their workflow; admins continue to use the admin fallback role.
    op.execute("""
        INSERT INTO role_permissions (role_id, resource, can_read, can_write, can_delete, can_export)
        SELECT cr.id, 'imaging', TRUE, TRUE, FALSE, FALSE
        FROM clinic_roles cr
        WHERE cr.role_key IN ('doctor', 'nurse', 'receptionist')
          AND cr.is_active IS TRUE
          AND NOT EXISTS (
              SELECT 1 FROM role_permissions rp
              WHERE rp.role_id = cr.id AND rp.resource = 'imaging'
          )
    """)


def downgrade():
    op.execute("DELETE FROM role_permissions WHERE resource = 'imaging'")
    op.drop_table("imaging_attachments")
    op.drop_table("imaging_events")
    op.drop_table("imaging_reports")
    op.drop_table("imaging_studies")
    op.drop_table("imaging_modalities")
