"""Add tenant-scoped laboratory orders, specimen chain of custody and verified results."""
from alembic import op
import sqlalchemy as sa

revision = "0046_laboratory_workflow"
down_revision = "0045_emergency_workflow"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "lab_tests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("specimen_type", sa.String(80), nullable=False),
        sa.Column("unit", sa.String(40)),
        sa.Column("reference_range", sa.String(255)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", "code", name="uq_lab_test_tenant_code"),
    )
    op.create_index("ix_lab_tests_tenant_id", "lab_tests", ["tenant_id"])

    op.create_table(
        "lab_orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("encounter_id", sa.Integer(), sa.ForeignKey("clinical_encounters.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("clinical_order_id", sa.Integer(), sa.ForeignKey("clinical_orders.id", ondelete="SET NULL"), unique=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("test_id", sa.Integer(), sa.ForeignKey("lab_tests.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("priority", sa.String(16), nullable=False, server_default="routine"),
        sa.Column("status", sa.String(24), nullable=False, server_default="requested"),
        sa.Column("instructions", sa.Text()),
        sa.Column("requested_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("priority IN ('routine','urgent','stat')", name="ck_lab_order_priority"),
        sa.CheckConstraint("status IN ('requested','collection_pending','collected','received','processing','result_pending','completed','cancelled','rejected')", name="ck_lab_order_status"),
    )
    op.create_index("ix_lab_orders_tenant_id", "lab_orders", ["tenant_id"])
    op.create_index("ix_lab_orders_encounter_id", "lab_orders", ["encounter_id"])
    op.create_index("ix_lab_orders_patient_id", "lab_orders", ["patient_id"])
    op.create_index("ix_lab_orders_test_id", "lab_orders", ["test_id"])
    op.create_index("ix_lab_orders_tenant_status_priority", "lab_orders", ["tenant_id", "status", "priority", "created_at"])
    op.create_index("ix_lab_orders_tenant_encounter", "lab_orders", ["tenant_id", "encounter_id"])

    op.create_table(
        "lab_specimens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("lab_orders.id", ondelete="RESTRICT"), nullable=False, unique=True),
        sa.Column("barcode", sa.String(80), nullable=False),
        sa.Column("specimen_type", sa.String(80), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("collected_at", sa.DateTime(timezone=True)),
        sa.Column("collected_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("received_at", sa.DateTime(timezone=True)),
        sa.Column("received_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("rejection_reason", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", "barcode", name="uq_lab_specimen_tenant_barcode"),
        sa.CheckConstraint("status IN ('pending','collected','received','rejected')", name="ck_lab_specimen_status"),
    )
    op.create_index("ix_lab_specimens_tenant_id", "lab_specimens", ["tenant_id"])

    op.create_table(
        "lab_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("lab_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("specimen_id", sa.Integer(), sa.ForeignKey("lab_specimens.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("value_text", sa.Text()),
        sa.Column("numeric_value", sa.Numeric(14, 4)),
        sa.Column("unit", sa.String(40)),
        sa.Column("reference_range", sa.String(255)),
        sa.Column("abnormal_flag", sa.String(16)),
        sa.Column("critical_flag", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("interpretation", sa.Text()),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("amendment_reason", sa.Text()),
        sa.Column("amended_from_id", sa.Integer(), sa.ForeignKey("lab_results.id", ondelete="RESTRICT")),
        sa.Column("entered_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("verified_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("abnormal_flag IS NULL OR abnormal_flag IN ('low','high','abnormal')", name="ck_lab_result_abnormal_flag"),
        sa.CheckConstraint("critical_flag IN (0,1)", name="ck_lab_result_critical_flag"),
        sa.CheckConstraint("status IN ('draft','verified','superseded')", name="ck_lab_result_status"),
    )
    op.create_index("ix_lab_results_tenant_id", "lab_results", ["tenant_id"])
    op.create_index("ix_lab_results_order_id", "lab_results", ["order_id"])
    op.create_index("ix_lab_results_specimen_id", "lab_results", ["specimen_id"])
    op.create_index("ix_lab_results_tenant_order_created", "lab_results", ["tenant_id", "order_id", "created_at"])

    op.create_table(
        "lab_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("lab_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_lab_events_tenant_id", "lab_events", ["tenant_id"])
    op.create_index("ix_lab_events_order_id", "lab_events", ["order_id"])


def downgrade():
    op.drop_index("ix_lab_events_order_id", table_name="lab_events")
    op.drop_index("ix_lab_events_tenant_id", table_name="lab_events")
    op.drop_table("lab_events")
    op.drop_index("ix_lab_results_tenant_order_created", table_name="lab_results")
    op.drop_index("ix_lab_results_specimen_id", table_name="lab_results")
    op.drop_index("ix_lab_results_order_id", table_name="lab_results")
    op.drop_index("ix_lab_results_tenant_id", table_name="lab_results")
    op.drop_table("lab_results")
    op.drop_index("ix_lab_specimens_tenant_id", table_name="lab_specimens")
    op.drop_table("lab_specimens")
    op.drop_index("ix_lab_orders_tenant_encounter", table_name="lab_orders")
    op.drop_index("ix_lab_orders_tenant_status_priority", table_name="lab_orders")
    op.drop_index("ix_lab_orders_test_id", table_name="lab_orders")
    op.drop_index("ix_lab_orders_patient_id", table_name="lab_orders")
    op.drop_index("ix_lab_orders_encounter_id", table_name="lab_orders")
    op.drop_index("ix_lab_orders_tenant_id", table_name="lab_orders")
    op.drop_table("lab_orders")
    op.drop_index("ix_lab_tests_tenant_id", table_name="lab_tests")
    op.drop_table("lab_tests")
