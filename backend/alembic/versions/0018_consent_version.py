"""Preserve the exact consent template version signed by each patient."""
from alembic import op
import sqlalchemy as sa


revision = "0018_consent_version"
down_revision = "0017_pay_txn_ref"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "consent_signatures",
        sa.Column("template_version", sa.Integer(), nullable=True),
    )
    op.execute(
        "UPDATE consent_signatures "
        "SET template_version = ("
        "SELECT consent_templates.version "
        "FROM consent_templates "
        "WHERE consent_templates.id = consent_signatures.template_id"
        ")"
    )
    op.alter_column(
        "consent_signatures",
        "template_version",
        existing_type=sa.Integer(),
        nullable=False,
        server_default="1",
    )
    op.create_index(
        "ix_consent_signature_patient_template_version",
        "consent_signatures",
        ["patient_id", "template_id", "template_version"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_consent_signature_patient_template_version",
        table_name="consent_signatures",
    )
    op.drop_column("consent_signatures", "template_version")
