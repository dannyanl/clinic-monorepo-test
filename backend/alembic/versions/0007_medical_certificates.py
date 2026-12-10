"""Medical certificates table

Revision ID: 0007_medical_certificates
Revises: 0006_v6_isolation
Create Date: 2026-06-07
"""
from alembic import op
from sqlalchemy import text

revision = "0007_medical_certificates"
down_revision = "0006_v6_isolation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()

    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS medical_certificates (
            id              SERIAL PRIMARY KEY,
            tenant_id       INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            patient_id      INTEGER NOT NULL REFERENCES patients(id),
            doctor_id       INTEGER NOT NULL REFERENCES doctors(id),
            appointment_id  INTEGER REFERENCES appointments(id) ON DELETE SET NULL,
            certificate_type VARCHAR(64) NOT NULL DEFAULT 'work',
            purpose         VARCHAR(255),
            content         TEXT NOT NULL,
            valid_days      INTEGER,
            serial_number   VARCHAR(32) NOT NULL UNIQUE,
            is_revoked      BOOLEAN NOT NULL DEFAULT FALSE,
            issued_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            expires_at      TIMESTAMPTZ,
            created_at      TIMESTAMP NOT NULL DEFAULT NOW()
        )
    """))

    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_medcert_tenant ON medical_certificates(tenant_id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_medcert_patient ON medical_certificates(patient_id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_medcert_serial ON medical_certificates(serial_number)"))

    # Add icd10_code / icd11_code to medical_records if missing
    conn.execute(text("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='medical_records' AND column_name='icd10_code'
            ) THEN
                ALTER TABLE medical_records ADD COLUMN icd10_code VARCHAR(16);
                ALTER TABLE medical_records ADD COLUMN icd11_code VARCHAR(16);
            END IF;
        END$$
    """))


def downgrade() -> None:
    op.get_bind().execute(text("DROP TABLE IF EXISTS medical_certificates"))
