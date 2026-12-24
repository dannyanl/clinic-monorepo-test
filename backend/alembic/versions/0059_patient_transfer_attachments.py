"""Destination-owned binary copies for approved cross-network patient attachments."""
from alembic import op
import sqlalchemy as sa

revision = "0059_patient_transfer_attachments"
down_revision = "0058_network_admin_grant_unique"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "patient_transferred_attachments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("transferred_record_id", sa.Integer(),
                  sa.ForeignKey("patient_transferred_records.id", ondelete="RESTRICT"),
                  nullable=False, unique=True),
        sa.Column("patient_id", sa.Integer(),
                  sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_tenant_id", sa.Integer(),
                  sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("destination_tenant_id", sa.Integer(),
                  sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_document_id", sa.Integer(), nullable=False),
        sa.Column("storage_path", sa.String(length=700), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("provenance_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.CheckConstraint("file_size > 0", name="ck_transferred_attachment_positive_size"),
        sa.UniqueConstraint("destination_tenant_id", "source_tenant_id", "source_document_id",
                            name="uq_transferred_attachment_source_per_destination"),
    )
    op.create_index("ix_patient_transferred_attachments_transferred_record_id",
                    "patient_transferred_attachments", ["transferred_record_id"])
    op.create_index("ix_patient_transferred_attachments_patient_id",
                    "patient_transferred_attachments", ["patient_id"])
    op.create_index("ix_patient_transferred_attachments_destination_tenant_id",
                    "patient_transferred_attachments", ["destination_tenant_id"])


def downgrade():
    op.drop_table("patient_transferred_attachments")
