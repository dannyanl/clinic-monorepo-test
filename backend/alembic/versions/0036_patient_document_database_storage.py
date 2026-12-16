"""Store patient medical document bytes in PostgreSQL for durable multi-instance access.

Revision ID: 0036_patient_document_database_storage
Revises: 0035_clinic_service_catalog
"""
from alembic import op
import sqlalchemy as sa

revision = "0036_patient_document_database_storage"
down_revision = "0035_clinic_service_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "patient_documents",
        sa.Column("file_data", sa.LargeBinary(), nullable=True),
    )
    op.add_column(
        "patient_documents",
        sa.Column(
            "storage_backend",
            sa.String(length=16),
            nullable=False,
            server_default="filesystem",
        ),
    )
    # Existing rows retain their legacy paths; future ORM inserts default to DB storage.
    op.alter_column(
        "patient_documents",
        "storage_backend",
        existing_type=sa.String(length=16),
        server_default="database",
    )


def downgrade() -> None:
    op.drop_column("patient_documents", "storage_backend")
    op.drop_column("patient_documents", "file_data")
