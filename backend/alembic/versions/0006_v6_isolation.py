"""v6 isolation: schedule appointment_type, break_minutes, backfill tenant_ids

Revision ID: 0006_v6_isolation
Revises: 0005_v6_features
Create Date: 2026-06-05
"""
from alembic import op
from sqlalchemy import text

revision = "0006_v6_isolation"
down_revision = "0005_v6_features"
branch_labels = None
depends_on = None


def _exec(conn, sql: str) -> None:
    conn.execute(text(sql))


def upgrade() -> None:
    conn = op.get_bind()

    # 1. schedules: appointment_type (allows per-type slot duration)
    _exec(conn, """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='schedules' AND column_name='appointment_type'
            ) THEN
                ALTER TABLE schedules ADD COLUMN appointment_type VARCHAR(32) DEFAULT NULL;
            END IF;
        END$$
    """)

    # 2. schedules: break_minutes between appointments
    _exec(conn, """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='schedules' AND column_name='break_minutes'
            ) THEN
                ALTER TABLE schedules ADD COLUMN break_minutes INTEGER NOT NULL DEFAULT 0;
            END IF;
        END$$
    """)

    # 3. appointments: ensure appointment_type exists
    _exec(conn, """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='appointments' AND column_name='appointment_type'
            ) THEN
                ALTER TABLE appointments ADD COLUMN appointment_type VARCHAR(32) NOT NULL DEFAULT 'consultation';
            END IF;
        END$$
    """)

    # 4. appointments: ensure duration_minutes exists
    _exec(conn, """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='appointments' AND column_name='duration_minutes'
            ) THEN
                ALTER TABLE appointments ADD COLUMN duration_minutes INTEGER NOT NULL DEFAULT 30;
            END IF;
        END$$
    """)

    # 5. appointments: patient_notes
    _exec(conn, """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='appointments' AND column_name='patient_notes'
            ) THEN
                ALTER TABLE appointments ADD COLUMN patient_notes TEXT;
            END IF;
        END$$
    """)

    # 6. doctors: ensure tenant_id column + index
    _exec(conn, """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='doctors' AND column_name='tenant_id'
            ) THEN
                ALTER TABLE doctors ADD COLUMN tenant_id INTEGER REFERENCES tenants(id) ON DELETE CASCADE;
            END IF;
        END$$
    """)
    _exec(conn, "CREATE INDEX IF NOT EXISTS ix_doctors_tenant_id ON doctors(tenant_id)")

    # 7. patients: ensure tenant_id column + index
    _exec(conn, """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='patients' AND column_name='tenant_id'
            ) THEN
                ALTER TABLE patients ADD COLUMN tenant_id INTEGER REFERENCES tenants(id) ON DELETE CASCADE;
            END IF;
        END$$
    """)
    _exec(conn, "CREATE INDEX IF NOT EXISTS ix_patients_tenant_id ON patients(tenant_id)")

    # 8. Backfill tenant_id on patients from their user
    _exec(conn, """
        UPDATE patients p
        SET tenant_id = u.tenant_id
        FROM users u
        WHERE p.user_id = u.id
          AND p.tenant_id IS NULL
          AND u.tenant_id IS NOT NULL
    """)

    # 9. Backfill tenant_id on doctors from their user
    _exec(conn, """
        UPDATE doctors d
        SET tenant_id = u.tenant_id
        FROM users u
        WHERE d.user_id = u.id
          AND d.tenant_id IS NULL
          AND u.tenant_id IS NOT NULL
    """)

    # 10. Backfill tenant_id on appointments from their doctor
    _exec(conn, """
        UPDATE appointments a
        SET tenant_id = d.tenant_id
        FROM doctors d
        WHERE a.doctor_id = d.id
          AND a.tenant_id IS NULL
          AND d.tenant_id IS NOT NULL
    """)


def downgrade() -> None:
    pass
