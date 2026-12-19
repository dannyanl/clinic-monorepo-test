"""Prevent duplicate signatures for the same patient and template version."""

from alembic import op


revision = "0019_unique_consent_signatures"
down_revision = "0018_consent_version"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index(
        "ix_consent_signature_patient_template_version",
        table_name="consent_signatures",
    )
    op.create_index(
        "uq_consent_signature_patient_template_version",
        "consent_signatures",
        ["patient_id", "template_id", "template_version"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_consent_signature_patient_template_version",
        table_name="consent_signatures",
    )
    op.create_index(
        "ix_consent_signature_patient_template_version",
        "consent_signatures",
        ["patient_id", "template_id", "template_version"],
    )
