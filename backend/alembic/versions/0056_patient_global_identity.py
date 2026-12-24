"""Introduce a stable patient identity and clinic memberships.

Revision ID: 0056_patient_global_identity
Revises: 0055_pharm_return_cash
"""
from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "0056_patient_global_identity"
down_revision = "0055_pharm_return_cash"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("patients", sa.Column("global_id", sa.String(length=36), nullable=True))
    op.add_column("patients", sa.Column("identity_country_code", sa.String(length=2), nullable=True))
    # A normalized, country-scoped document identifier is unique when supplied.
    # Partial indexes are supported by the production PostgreSQL and test SQLite databases.
    op.create_index(
        "uq_patients_identity_country_dni",
        "patients",
        [sa.text("lower(dni)"), sa.text("upper(identity_country_code)")],
        unique=True,
        postgresql_where=sa.text("dni IS NOT NULL AND identity_country_code IS NOT NULL AND deleted_at IS NULL"),
        sqlite_where=sa.text("dni IS NOT NULL AND identity_country_code IS NOT NULL AND deleted_at IS NULL"),
    )
    connection = op.get_bind()
    patient_ids = connection.execute(sa.text("SELECT id FROM patients")).scalars().all()
    for patient_id in patient_ids:
        connection.execute(
            sa.text("UPDATE patients SET global_id = :global_id WHERE id = :patient_id"),
            {"global_id": str(uuid4()), "patient_id": patient_id},
        )
    with op.batch_alter_table("patients") as batch_op:
        batch_op.alter_column("global_id", existing_type=sa.String(length=36), nullable=False)
    op.create_index("ix_patients_global_id", "patients", ["global_id"], unique=True)

    op.add_column(
        "users",
        sa.Column("active_tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_users_active_tenant_id", "users", ["active_tenant_id"])
    connection.execute(sa.text(
        "UPDATE users SET active_tenant_id = tenant_id WHERE role = 'patient' AND tenant_id IS NOT NULL"
    ))

    op.create_table(
        "patient_clinic_memberships",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("source", sa.String(length=24), nullable=False, server_default="home"),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("patient_id", "tenant_id", name="uq_patient_clinic_membership"),
        sa.CheckConstraint("status IN ('active', 'revoked')", name="ck_patient_clinic_membership_status"),
        sa.CheckConstraint("source IN ('home', 'network', 'patient_opt_in')", name="ck_patient_clinic_membership_source"),
    )
    op.create_index("ix_patient_clinic_memberships_patient_id", "patient_clinic_memberships", ["patient_id"])
    op.create_index("ix_patient_clinic_memberships_tenant_id", "patient_clinic_memberships", ["tenant_id"])

    tenants = connection.execute(sa.text(
        "SELECT id, network_id, status FROM tenants"
    )).mappings().all()
    active_tenants = [dict(row) for row in tenants if row["status"] == "active"]
    tenant_by_id = {row["id"]: row for row in tenants}
    patients = connection.execute(sa.text(
        "SELECT id, tenant_id FROM patients WHERE tenant_id IS NOT NULL"
    )).mappings().all()
    for patient in patients:
        home = tenant_by_id.get(patient["tenant_id"])
        if not home:
            continue
        memberships = [(home["id"], "home", True)]
        if home["network_id"] is not None:
            memberships.extend(
                (tenant["id"], "network", False)
                for tenant in active_tenants
                if tenant["id"] != home["id"] and tenant["network_id"] == home["network_id"]
            )
        for tenant_id, source, primary in memberships:
            connection.execute(sa.text("""
                INSERT INTO patient_clinic_memberships
                    (patient_id, tenant_id, status, source, is_primary, created_at)
                VALUES (:patient_id, :tenant_id, 'active', :source, :is_primary, CURRENT_TIMESTAMP)
            """), {
                "patient_id": patient["id"], "tenant_id": tenant_id,
                "source": source, "is_primary": primary,
            })


def downgrade():
    op.drop_index("ix_patient_clinic_memberships_tenant_id", table_name="patient_clinic_memberships")
    op.drop_index("ix_patient_clinic_memberships_patient_id", table_name="patient_clinic_memberships")
    op.drop_table("patient_clinic_memberships")
    op.drop_index("ix_users_active_tenant_id", table_name="users")
    op.drop_column("users", "active_tenant_id")
    op.drop_index("uq_patients_identity_country_dni", table_name="patients")
    op.drop_index("ix_patients_global_id", table_name="patients")
    with op.batch_alter_table("patients") as batch_op:
        batch_op.drop_column("identity_country_code")
        batch_op.drop_column("global_id")
