"""Scope physical clinic locations to their owning tenant.

Revision ID: 0025_tenant_scoped_locations
Revises: 0024_consent_signature_retention
"""
from alembic import op
import sqlalchemy as sa

revision = "0025_tenant_scoped_locations"
down_revision = "0024_consent_signature_retention"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("locations", sa.Column("tenant_id", sa.Integer(), nullable=True))

    # Infer ownership only when every existing reference agrees on exactly
    # one tenant. Ambiguous and unreferenced legacy rows remain NULL and are
    # deliberately hidden by tenant-scoped APIs until an administrator maps
    # them explicitly. Never guess an owner during a medical-data migration.
    op.execute("""
        WITH ownership AS (
            SELECT location_id, tenant_id FROM doctors
             WHERE location_id IS NOT NULL AND tenant_id IS NOT NULL
            UNION
            SELECT s.location_id, d.tenant_id
              FROM schedules s JOIN doctors d ON d.id = s.doctor_id
             WHERE s.location_id IS NOT NULL AND d.tenant_id IS NOT NULL
            UNION
            SELECT a.location_id, a.tenant_id FROM appointments a
             WHERE a.location_id IS NOT NULL AND a.tenant_id IS NOT NULL
        ), unique_owners AS (
            SELECT location_id, MIN(tenant_id) AS tenant_id
              FROM ownership GROUP BY location_id
             HAVING COUNT(DISTINCT tenant_id) = 1
        )
        UPDATE locations l SET tenant_id = u.tenant_id
          FROM unique_owners u WHERE l.id = u.location_id
    """)

    op.create_foreign_key(
        "fk_locations_tenant_id_tenants", "locations", "tenants",
        ["tenant_id"], ["id"], ondelete="CASCADE",
    )
    # Drop the legacy global unique constraint so different clinics may use
    # the same display name. Preserve uniqueness within each tenant.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for constraint in inspector.get_unique_constraints("locations"):
        if constraint.get("column_names") == ["name"]:
            op.drop_constraint(constraint["name"], "locations", type_="unique")
    op.create_unique_constraint(
        "uq_locations_tenant_name", "locations", ["tenant_id", "name"]
    )
    op.create_index("ix_locations_tenant_id", "locations", ["tenant_id"])


def downgrade() -> None:
    op.drop_index("ix_locations_tenant_id", table_name="locations")
    op.drop_constraint("uq_locations_tenant_name", "locations", type_="unique")
    op.create_unique_constraint("locations_name_key", "locations", ["name"])
    op.drop_constraint("fk_locations_tenant_id_tenants", "locations", type_="foreignkey")
    op.drop_column("locations", "tenant_id")
