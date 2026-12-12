"""Make signed consent records append-only and retain verifiable snapshots.

Revision ID: 0022_immutable_consent_signatures
Revises: 0021_consent_template_tenant
"""
from alembic import op
import sqlalchemy as sa


revision = "0022_immutable_consent_signatures"
down_revision = "0021_consent_template_tenant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("consent_signatures", sa.Column("snapshot_code", sa.String(64), nullable=True))
    op.add_column("consent_signatures", sa.Column("snapshot_title", sa.String(255), nullable=True))
    op.add_column("consent_signatures", sa.Column("snapshot_sha256", sa.String(64), nullable=True))
    op.add_column("consent_signatures", sa.Column("signature_sha256", sa.String(64), nullable=True))

    # Existing records remain NULL because their original title/code cannot be
    # reconstructed reliably. New records receive both hashes in the API.
    op.execute("""
        CREATE OR REPLACE FUNCTION prevent_consent_signature_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'consent signatures are immutable';
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER trg_consent_signatures_immutable
        BEFORE UPDATE OR DELETE ON consent_signatures
        FOR EACH ROW EXECUTE FUNCTION prevent_consent_signature_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_consent_signatures_immutable ON consent_signatures")
    op.execute("DROP FUNCTION IF EXISTS prevent_consent_signature_mutation()")
    op.drop_column("consent_signatures", "signature_sha256")
    op.drop_column("consent_signatures", "snapshot_sha256")
    op.drop_column("consent_signatures", "snapshot_title")
    op.drop_column("consent_signatures", "snapshot_code")
