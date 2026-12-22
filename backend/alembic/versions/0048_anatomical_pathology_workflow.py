"""Add tenant-scoped anatomical pathology cases, specimens and signed reports."""
from alembic import op
import sqlalchemy as sa

revision = "0048_anatomical_pathology_workflow"
down_revision = "0047_imaging_radiology_workflow"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "pathology_cases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("encounter_id", sa.Integer(), sa.ForeignKey("clinical_encounters.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("clinical_order_id", sa.Integer(), sa.ForeignKey("clinical_orders.id", ondelete="SET NULL"), unique=True),
        sa.Column("lab_specimen_id", sa.Integer(), sa.ForeignKey("lab_specimens.id", ondelete="RESTRICT")),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("accession_number", sa.String(80), nullable=False),
        sa.Column("case_type", sa.String(24), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="received"),
        sa.Column("priority", sa.String(16), nullable=False, server_default="routine"),
        sa.Column("clinical_history", sa.Text()),
        sa.Column("requested_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("case_type IN ('biopsy','cytology','histology','surgical_pathology','other')", name="ck_pathology_case_type"),
        sa.CheckConstraint("status IN ('received','grossing','processing','slides_ready','diagnosis_pending','reported','cancelled')", name="ck_pathology_case_status"),
        sa.CheckConstraint("priority IN ('routine','urgent','stat')", name="ck_pathology_case_priority"),
    )
    op.create_index("ix_pathology_cases_tenant_id", "pathology_cases", ["tenant_id"])
    op.create_index("ix_pathology_cases_encounter_id", "pathology_cases", ["encounter_id"])
    op.create_index("ix_pathology_cases_patient_id", "pathology_cases", ["patient_id"])
    op.create_index("ix_pathology_cases_tenant_status_received", "pathology_cases", ["tenant_id", "status", "received_at"])
    op.create_index("ix_pathology_cases_tenant_accession", "pathology_cases", ["tenant_id", "accession_number"], unique=True)

    op.create_table(
        "pathology_specimens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("case_id", sa.Integer(), sa.ForeignKey("pathology_cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("barcode", sa.String(80), nullable=False),
        sa.Column("site", sa.String(160), nullable=False),
        sa.Column("container_label", sa.String(160)),
        sa.Column("fixative", sa.String(80)),
        sa.Column("condition", sa.String(24), nullable=False, server_default="acceptable"),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("condition IN ('acceptable','compromised','rejected')", name="ck_pathology_specimen_condition"),
    )
    op.create_index("ix_pathology_specimens_tenant_id", "pathology_specimens", ["tenant_id"])
    op.create_index("ix_pathology_specimens_case_id", "pathology_specimens", ["case_id"])
    op.create_index("ix_pathology_specimens_tenant_barcode", "pathology_specimens", ["tenant_id", "barcode"], unique=True)

    op.create_table(
        "pathology_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("case_id", sa.Integer(), sa.ForeignKey("pathology_cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_pathology_events_tenant_id", "pathology_events", ["tenant_id"])
    op.create_index("ix_pathology_events_case_id", "pathology_events", ["case_id"])

    op.create_table(
        "pathology_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("case_id", sa.Integer(), sa.ForeignKey("pathology_cases.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("macroscopic_description", sa.Text()),
        sa.Column("microscopic_description", sa.Text(), nullable=False),
        sa.Column("diagnosis", sa.Text(), nullable=False),
        sa.Column("comment", sa.Text()),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("amendment_reason", sa.Text()),
        sa.Column("amended_from_id", sa.Integer(), sa.ForeignKey("pathology_reports.id", ondelete="RESTRICT")),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("signed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("signed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('draft','final','superseded')", name="ck_pathology_report_status"),
    )
    op.create_index("ix_pathology_reports_tenant_id", "pathology_reports", ["tenant_id"])
    op.create_index("ix_pathology_reports_case_id", "pathology_reports", ["case_id"])
    op.create_index("ix_pathology_reports_tenant_case_created", "pathology_reports", ["tenant_id", "case_id", "created_at"])

    op.execute("""
        INSERT INTO role_permissions (role_id, resource, can_read, can_write, can_delete, can_export)
        SELECT cr.id, 'pathology', TRUE, TRUE, FALSE, FALSE
        FROM clinic_roles cr
        WHERE cr.role_key IN ('doctor', 'nurse')
          AND cr.is_active IS TRUE
          AND NOT EXISTS (
              SELECT 1 FROM role_permissions rp
              WHERE rp.role_id = cr.id AND rp.resource = 'pathology'
          )
    """)


def downgrade():
    op.execute("DELETE FROM role_permissions WHERE resource = 'pathology'")
    op.drop_table("pathology_reports")
    op.drop_table("pathology_events")
    op.drop_table("pathology_specimens")
    op.drop_table("pathology_cases")
