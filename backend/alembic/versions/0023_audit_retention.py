"""Retain audit history independently and enforce append-only audit tables.

Revision ID: 0023_audit_retention
Revises: 0022_consent_immutable
"""
from alembic import op


revision = "0023_audit_retention"
down_revision = "0022_consent_immutable"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Audit identifiers are historical references, not foreign keys. Deleting
    # a patient, user, or clinic must never erase its audit evidence.
    op.drop_constraint("phi_access_logs_tenant_id_fkey", "phi_access_logs", type_="foreignkey")
    op.drop_constraint("phi_access_logs_user_id_fkey", "phi_access_logs", type_="foreignkey")
    op.drop_constraint("phi_access_logs_patient_id_fkey", "phi_access_logs", type_="foreignkey")
    op.drop_constraint("activity_logs_user_id_fkey", "activity_logs", type_="foreignkey")
    op.create_index("ix_phi_access_logs_user_id", "phi_access_logs", ["user_id"])
    op.create_index("ix_activity_logs_user_id", "activity_logs", ["user_id"])

    op.execute("""
        CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit logs are append-only';
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER trg_phi_access_logs_append_only
        BEFORE UPDATE OR DELETE ON phi_access_logs
        FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation()
    """)
    op.execute("""
        CREATE TRIGGER trg_activity_logs_append_only
        BEFORE UPDATE OR DELETE ON activity_logs
        FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_activity_logs_append_only ON activity_logs")
    op.execute("DROP TRIGGER IF EXISTS trg_phi_access_logs_append_only ON phi_access_logs")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_log_mutation()")
    op.drop_index("ix_activity_logs_user_id", table_name="activity_logs")
    op.drop_index("ix_phi_access_logs_user_id", table_name="phi_access_logs")
    op.create_foreign_key(
        "phi_access_logs_tenant_id_fkey", "phi_access_logs", "tenants",
        ["tenant_id"], ["id"], ondelete="CASCADE",
    )
    op.create_foreign_key(
        "phi_access_logs_user_id_fkey", "phi_access_logs", "users",
        ["user_id"], ["id"], ondelete="SET NULL",
    )
    op.create_foreign_key(
        "phi_access_logs_patient_id_fkey", "phi_access_logs", "patients",
        ["patient_id"], ["id"], ondelete="CASCADE",
    )
    op.create_foreign_key(
        "activity_logs_user_id_fkey", "activity_logs", "users",
        ["user_id"], ["id"], ondelete="SET NULL",
    )
