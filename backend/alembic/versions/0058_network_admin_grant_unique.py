"""Enforce unique exact-scope network administrator grants."""
from alembic import op
import sqlalchemy as sa

revision = "0058_network_admin_grant_unique"
down_revision = "0057_patient_record_transfers"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    duplicate_networks = bind.execute(sa.text("""
        SELECT network_id, user_id, COUNT(*) AS duplicate_count
        FROM tenant_network_admins
        WHERE network_id IS NOT NULL
        GROUP BY network_id, user_id
        HAVING COUNT(*) > 1
        LIMIT 1
    """)).first()
    duplicate_clinics = bind.execute(sa.text("""
        SELECT tenant_id, user_id, COUNT(*) AS duplicate_count
        FROM tenant_network_admins
        WHERE tenant_id IS NOT NULL
        GROUP BY tenant_id, user_id
        HAVING COUNT(*) > 1
        LIMIT 1
    """)).first()
    if duplicate_networks or duplicate_clinics:
        raise RuntimeError(
            "Cannot apply 0058_network_admin_grant_unique: duplicate grant rows "
            "exist for an exact network/clinic and user scope. Resolve duplicates "
            "through an audited administrative process, then retry. No rows were changed."
        )

    op.create_index(
        "uq_network_admin_network_user", "tenant_network_admins",
        ["network_id", "user_id"], unique=True,
        postgresql_where=sa.text("network_id IS NOT NULL"),
        sqlite_where=sa.text("network_id IS NOT NULL"),
    )
    op.create_index(
        "uq_network_admin_tenant_user", "tenant_network_admins",
        ["tenant_id", "user_id"], unique=True,
        postgresql_where=sa.text("tenant_id IS NOT NULL"),
        sqlite_where=sa.text("tenant_id IS NOT NULL"),
    )


def downgrade():
    op.drop_index("uq_network_admin_tenant_user", table_name="tenant_network_admins")
    op.drop_index("uq_network_admin_network_user", table_name="tenant_network_admins")
