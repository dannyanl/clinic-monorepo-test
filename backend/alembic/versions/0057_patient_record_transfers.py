"""Controlled cross-network patient record transfer."""
from alembic import op
import sqlalchemy as sa

revision = "0057_patient_record_transfers"
down_revision = "0056_patient_global_identity"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("tenant_network_admins",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("network_id", sa.Integer(), sa.ForeignKey("tenant_networks.id", ondelete="CASCADE")),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE")),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("(network_id IS NOT NULL AND tenant_id IS NULL) OR (network_id IS NULL AND tenant_id IS NOT NULL)", name="ck_network_admin_exact_scope"),
        sa.UniqueConstraint("network_id", "tenant_id", "user_id", name="uq_network_admin_scope_user"))
    for c in ("network_id", "tenant_id", "user_id"):
        op.create_index("ix_tenant_network_admins_" + c, "tenant_network_admins", [c])
    op.create_table("patient_record_transfer_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("destination_tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_network_id", sa.Integer(), sa.ForeignKey("tenant_networks.id", ondelete="SET NULL")),
        sa.Column("destination_network_id", sa.Integer(), sa.ForeignKey("tenant_networks.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(32), nullable=False, server_default="submitted"),
        sa.Column("reason", sa.Text()),
        sa.Column("patient_consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("reviewed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(80), nullable=False),
        sa.Column("clarification_message", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('submitted','under_review','needs_clarification','approved_partially','rejected','transferred','cancelled','expired','failed')", name="ck_patient_transfer_status"),
        sa.UniqueConstraint("patient_id", "idempotency_key", name="uq_patient_transfer_idempotency"))
    for c in ("patient_id", "source_tenant_id", "destination_tenant_id", "status"):
        op.create_index("ix_patient_record_transfer_requests_" + c, "patient_record_transfer_requests", [c])
    op.create_table("patient_record_transfer_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("request_id", sa.Integer(), sa.ForeignKey("patient_record_transfer_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_type", sa.String(48), nullable=False),
        sa.Column("source_record_id", sa.String(80), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("source_checksum", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("request_id", "resource_type", "source_record_id", name="uq_transfer_request_source_item"))
    op.create_index("ix_patient_record_transfer_items_request_id", "patient_record_transfer_items", ["request_id"])
    op.create_table("patient_transferred_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("request_id", sa.Integer(), sa.ForeignKey("patient_record_transfer_requests.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("transfer_item_id", sa.Integer(), sa.ForeignKey("patient_record_transfer_items.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("destination_tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_resource_type", sa.String(48), nullable=False),
        sa.Column("source_record_id", sa.String(80), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("checksum_sha256", sa.String(64), nullable=False),
        sa.Column("approved_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("provenance_json", sa.Text(), nullable=False),
        sa.UniqueConstraint("transfer_item_id", name="uq_imported_transfer_item"),
        sa.UniqueConstraint("destination_tenant_id", "source_tenant_id", "source_resource_type", "source_record_id", name="uq_imported_source_record_per_tenant"))
    for c in ("request_id", "patient_id", "destination_tenant_id"):
        op.create_index("ix_patient_transferred_records_" + c, "patient_transferred_records", [c])

def downgrade():
    op.drop_table("patient_transferred_records")
    op.drop_table("patient_record_transfer_items")
    op.drop_table("patient_record_transfer_requests")
    op.drop_table("tenant_network_admins")
