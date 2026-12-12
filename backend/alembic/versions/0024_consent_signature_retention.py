"""Preserve immutable consent evidence when patient rows are deleted.

Revision ID: 0024_consent_signature_retention
Revises: 0023_audit_retention
"""
from alembic import op
import sqlalchemy as sa


revision = "0024_consent_signature_retention"
down_revision = "0023_audit_retention"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Consent signatures are immutable legal evidence. A cascading FK would
    # invoke the append-only trigger and either block patient deletion or
    # destroy the evidence if the trigger were absent. Keep patient_id as a
    # historical identifier, as with PHI audit records.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for foreign_key in inspector.get_foreign_keys("consent_signatures"):
        if (
            foreign_key.get("constrained_columns") == ["patient_id"]
            and foreign_key.get("referred_table") == "patients"
        ):
            op.drop_constraint(
                foreign_key["name"],
                "consent_signatures",
                type_="foreignkey",
            )


def downgrade() -> None:
    # Restores the previous schema contract. This downgrade is not suitable
    # when patient rows have been physically deleted while signatures remain.
    op.create_foreign_key(
        "consent_signatures_patient_id_fkey",
        "consent_signatures",
        "patients",
        ["patient_id"],
        ["id"],
        ondelete="CASCADE",
    )
