"""v6 features: networks, clinic roles, patient docs, inventory enhancements, appt types

Revision ID: 0005_v6_features
Revises: 0004_v5_international
Create Date: 2026-06-05
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import text

revision = "0005_v6_features"
down_revision = "0004_v5_international"
branch_labels = None
depends_on = None


def _col_exists(conn, table, column):
    result = conn.execute(text(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name=:t AND column_name=:c"
    ), {"t": table, "c": column}).scalar()
    return result is not None


def upgrade() -> None:
    conn = op.get_bind()

    # ── Tenant Networks ───────────────────────────────────────────────────────
    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS tenant_networks (
            id SERIAL PRIMARY KEY,
            name VARCHAR(160) NOT NULL,
            description TEXT,
            owner_email VARCHAR(255),
            created_at TIMESTAMP DEFAULT now() NOT NULL,
            updated_at TIMESTAMP DEFAULT now() NOT NULL
        )
    """))

    # ── Clinic Roles ──────────────────────────────────────────────────────────
    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS clinic_roles (
            id SERIAL PRIMARY KEY,
            tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            name VARCHAR(100) NOT NULL,
            description TEXT,
            is_active BOOLEAN NOT NULL DEFAULT true,
            created_at TIMESTAMP DEFAULT now() NOT NULL,
            updated_at TIMESTAMP DEFAULT now() NOT NULL
        )
    """))
    conn.execute(text(
        "CREATE INDEX IF NOT EXISTS ix_clinic_roles_tenant ON clinic_roles (tenant_id)"
    ))

    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS role_permissions (
            id SERIAL PRIMARY KEY,
            role_id INTEGER NOT NULL REFERENCES clinic_roles(id) ON DELETE CASCADE,
            resource VARCHAR(64) NOT NULL,
            can_read BOOLEAN NOT NULL DEFAULT false,
            can_write BOOLEAN NOT NULL DEFAULT false,
            can_delete BOOLEAN NOT NULL DEFAULT false,
            can_export BOOLEAN NOT NULL DEFAULT false
        )
    """))
    conn.execute(text(
        "CREATE INDEX IF NOT EXISTS ix_role_permissions_role ON role_permissions (role_id)"
    ))

    # ── Patient Documents ─────────────────────────────────────────────────────
    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS patient_documents (
            id SERIAL PRIMARY KEY,
            patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
            tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            uploaded_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            title VARCHAR(255) NOT NULL,
            description TEXT,
            file_path VARCHAR(500) NOT NULL,
            file_name VARCHAR(255) NOT NULL,
            file_size INTEGER,
            mime_type VARCHAR(128),
            document_date TIMESTAMP WITH TIME ZONE,
            created_at TIMESTAMP DEFAULT now() NOT NULL
        )
    """))
    conn.execute(text(
        "CREATE INDEX IF NOT EXISTS ix_patient_documents_patient ON patient_documents (patient_id)"
    ))
    conn.execute(text(
        "CREATE INDEX IF NOT EXISTS ix_patient_documents_tenant ON patient_documents (tenant_id)"
    ))

    # ── Add columns to tenants ────────────────────────────────────────────────
    for col, defn in [
        ("address_line", "VARCHAR(500)"),
        ("latitude", "FLOAT"),
        ("longitude", "FLOAT"),
        ("city", "VARCHAR(120)"),
        ("country", "VARCHAR(80)"),
        ("phone", "VARCHAR(40)"),
        ("network_id", "INTEGER REFERENCES tenant_networks(id) ON DELETE SET NULL"),
    ]:
        if not _col_exists(conn, "tenants", col):
            conn.execute(text(f"ALTER TABLE tenants ADD COLUMN {col} {defn}"))

    conn.execute(text(
        "CREATE INDEX IF NOT EXISTS ix_tenants_network ON tenants (network_id)"
    ))

    # ── Add clinic_role_id to users ───────────────────────────────────────────
    if not _col_exists(conn, "users", "clinic_role_id"):
        conn.execute(text(
            "ALTER TABLE users ADD COLUMN clinic_role_id INTEGER "
            "REFERENCES clinic_roles(id) ON DELETE SET NULL"
        ))

    # ── Inventory enhancements ────────────────────────────────────────────────
    if not _col_exists(conn, "inventory_items", "tenant_id"):
        conn.execute(text(
            "ALTER TABLE inventory_items ADD COLUMN tenant_id INTEGER "
            "REFERENCES tenants(id) ON DELETE CASCADE"
        ))
        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_inventory_items_tenant ON inventory_items (tenant_id)"
        ))
    if not _col_exists(conn, "inventory_items", "medication_type"):
        conn.execute(text(
            "ALTER TABLE inventory_items ADD COLUMN medication_type VARCHAR(32) NOT NULL DEFAULT 'supply'"
        ))
    if not _col_exists(conn, "inventory_items", "updated_at"):
        conn.execute(text(
            "ALTER TABLE inventory_items ADD COLUMN updated_at TIMESTAMP DEFAULT now()"
        ))

    if not _col_exists(conn, "inventory_movements", "tenant_id"):
        conn.execute(text(
            "ALTER TABLE inventory_movements ADD COLUMN tenant_id INTEGER "
            "REFERENCES tenants(id) ON DELETE CASCADE"
        ))
        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_inventory_movements_tenant ON inventory_movements (tenant_id)"
        ))
    if not _col_exists(conn, "inventory_movements", "movement_type"):
        conn.execute(text(
            "ALTER TABLE inventory_movements ADD COLUMN movement_type VARCHAR(32) NOT NULL DEFAULT 'manual'"
        ))
    if not _col_exists(conn, "inventory_movements", "prescription_id"):
        conn.execute(text(
            "ALTER TABLE inventory_movements ADD COLUMN prescription_id INTEGER "
            "REFERENCES prescriptions(id) ON DELETE SET NULL"
        ))

    # ── Appointment enhancements ──────────────────────────────────────────────
    if not _col_exists(conn, "appointments", "appointment_type"):
        conn.execute(text(
            "ALTER TABLE appointments ADD COLUMN appointment_type VARCHAR(32) NOT NULL DEFAULT 'consultation'"
        ))
    if not _col_exists(conn, "appointments", "duration_minutes"):
        conn.execute(text(
            "ALTER TABLE appointments ADD COLUMN duration_minutes INTEGER NOT NULL DEFAULT 30"
        ))
    if not _col_exists(conn, "appointments", "patient_notes"):
        conn.execute(text(
            "ALTER TABLE appointments ADD COLUMN patient_notes TEXT"
        ))


def downgrade() -> None:
    pass  # non-destructive rollback not implemented
