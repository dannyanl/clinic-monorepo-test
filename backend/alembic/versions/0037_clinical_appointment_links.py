"""Connect appointments, catalog services, consents and documents.

Revision ID: 0037_clinical_appointment_links
Revises: 0036_patient_doc_db_storage
"""
from alembic import op
import sqlalchemy as sa

revision = "0037_clinical_appt_links"
down_revision = "0036_patient_doc_db_storage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("appointments", sa.Column("clinic_service_id", sa.Integer(), nullable=True))
    op.add_column("appointments", sa.Column("clinic_service_name_snapshot", sa.String(160), nullable=True))
    op.add_column("appointments", sa.Column("clinic_service_duration_snapshot", sa.Integer(), nullable=True))
    op.add_column("appointments", sa.Column("clinic_service_price_snapshot", sa.Numeric(12, 2), nullable=True))
    op.add_column("appointments", sa.Column("clinic_service_currency_snapshot", sa.String(8), nullable=True))
    op.create_foreign_key(
        "fk_appointments_clinic_service_id", "appointments", "clinic_services",
        ["clinic_service_id"], ["id"], ondelete="SET NULL",
    )
    op.create_index("ix_appointments_clinic_service_id", "appointments", ["clinic_service_id"])

    op.add_column("consent_signatures", sa.Column("appointment_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_consent_signatures_appointment_id", "consent_signatures", "appointments",
        ["appointment_id"], ["id"], ondelete="SET NULL",
    )
    op.create_index("ix_consent_signatures_appointment_id", "consent_signatures", ["appointment_id"])

    op.add_column("patient_documents", sa.Column("appointment_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_patient_documents_appointment_id", "patient_documents", "appointments",
        ["appointment_id"], ["id"], ondelete="SET NULL",
    )
    op.create_index("ix_patient_documents_appointment_id", "patient_documents", ["appointment_id"])


def downgrade() -> None:
    op.drop_index("ix_patient_documents_appointment_id", table_name="patient_documents")
    op.drop_constraint("fk_patient_documents_appointment_id", "patient_documents", type_="foreignkey")
    op.drop_column("patient_documents", "appointment_id")

    op.drop_index("ix_consent_signatures_appointment_id", table_name="consent_signatures")
    op.drop_constraint("fk_consent_signatures_appointment_id", "consent_signatures", type_="foreignkey")
    op.drop_column("consent_signatures", "appointment_id")

    op.drop_index("ix_appointments_clinic_service_id", table_name="appointments")
    op.drop_constraint("fk_appointments_clinic_service_id", "appointments", type_="foreignkey")
    op.drop_column("appointments", "clinic_service_currency_snapshot")
    op.drop_column("appointments", "clinic_service_price_snapshot")
    op.drop_column("appointments", "clinic_service_duration_snapshot")
    op.drop_column("appointments", "clinic_service_name_snapshot")
    op.drop_column("appointments", "clinic_service_id")
