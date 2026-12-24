"""Enforce one active grant identity per exact network or clinic scope."""
from alembic import op
import sqlalchemy as sa

revision = "0058_network_admin_grant_unique"
down_revision = "0057_patient_record_transfers"
branch_labels = None
depends_on = None


def upgrade():
    # Existing duplicate active/inactive rows are not expected in the demo data.
    # The API reactivates an existing row instead of creating a second one.
    op.create_index(
        "uq_network_admin_network_user",
        "tenant_network_admins",
        ["network_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("network_id IS NOT NULL"),
        sqlite_where=sa.text("network_id IS NOT NULL"),
    )
    op.create_index(
        "uq_network_admin_tenant_user",
        "tenant_network_admins",
        ["tenant_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("tenant_id IS NOT NULL"),
        sqlite_where=sa.text("tenant_id IS NOT NULL"),
    )


def downgrade():
    op.drop_index("uq_network_admin_tenant_user", table_name="tenant_network_admins")
    op.drop_index("uq_network_admin_network_user", table_name="tenant_network_admins")
