"""Add SaaS plans, subscriptions, invoices and usage metering.

Revision ID: 0029_saas_billing
Revises: 0028_clinic_onboarding
"""
from alembic import op
import sqlalchemy as sa

revision = "0029_saas_billing"
down_revision = "0028_clinic_onboarding"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saas_plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("currency", sa.String(8), nullable=False, server_default="USD"),
        sa.Column("monthly_price_cents", sa.Integer()),
        sa.Column("yearly_price_cents", sa.Integer()),
        sa.Column("max_staff", sa.Integer()),
        sa.Column("max_doctors", sa.Integer()),
        sa.Column("max_patients", sa.Integer()),
        sa.Column("max_appointments_month", sa.Integer()),
        sa.Column("features", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("code", name="uq_saas_plans_code"),
    )
    op.create_index("ix_saas_plans_code", "saas_plans", ["code"], unique=True)

    op.create_table(
        "saas_subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("saas_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False, server_default="stripe"),
        sa.Column("status", sa.String(32), nullable=False, server_default="incomplete"),
        sa.Column("billing_interval", sa.String(16), nullable=False),
        sa.Column("provider_customer_id", sa.String(255)),
        sa.Column("provider_subscription_id", sa.String(255)),
        sa.Column("checkout_session_id", sa.String(255)),
        sa.Column("current_period_start", sa.DateTime(timezone=True)),
        sa.Column("current_period_end", sa.DateTime(timezone=True)),
        sa.Column("trial_ends_at", sa.DateTime(timezone=True)),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("canceled_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("provider_subscription_id", name="uq_saas_subscriptions_provider_subscription"),
        sa.UniqueConstraint("checkout_session_id", name="uq_saas_subscriptions_checkout_session"),
    )
    op.create_index("ix_saas_subscriptions_tenant_id", "saas_subscriptions", ["tenant_id"])
    op.create_index("ix_saas_subscriptions_status", "saas_subscriptions", ["status"])
    op.create_index("ix_saas_subscriptions_provider_customer_id", "saas_subscriptions", ["provider_customer_id"])

    op.create_table(
        "saas_invoices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subscription_id", sa.Integer(), sa.ForeignKey("saas_subscriptions.id", ondelete="SET NULL")),
        sa.Column("provider_invoice_id", sa.String(255), nullable=False),
        sa.Column("invoice_number", sa.String(128)),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("amount_due_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("amount_paid_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(8), nullable=False, server_default="USD"),
        sa.Column("hosted_invoice_url", sa.String(1000)),
        sa.Column("invoice_pdf_url", sa.String(1000)),
        sa.Column("period_start", sa.DateTime(timezone=True)),
        sa.Column("period_end", sa.DateTime(timezone=True)),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("provider_invoice_id", name="uq_saas_invoices_provider_invoice"),
    )
    op.create_index("ix_saas_invoices_tenant_id", "saas_invoices", ["tenant_id"])
    op.create_index("ix_saas_invoices_subscription_id", "saas_invoices", ["subscription_id"])

    op.create_table(
        "saas_usage_counters",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("metric", sa.String(64), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "metric", "period_start", name="uq_saas_usage_tenant_metric_period"),
    )
    op.create_index("ix_saas_usage_counters_tenant_id", "saas_usage_counters", ["tenant_id"])

    op.bulk_insert(
        sa.table(
            "saas_plans",
            sa.column("code", sa.String), sa.column("name", sa.String),
            sa.column("description", sa.Text), sa.column("currency", sa.String),
            sa.column("monthly_price_cents", sa.Integer), sa.column("yearly_price_cents", sa.Integer),
            sa.column("max_staff", sa.Integer), sa.column("max_doctors", sa.Integer),
            sa.column("max_patients", sa.Integer), sa.column("max_appointments_month", sa.Integer),
            sa.column("features", sa.JSON), sa.column("is_active", sa.Boolean), sa.column("sort_order", sa.Integer),
        ),
        [
            {"code": "starter", "name": "Starter", "description": "Plan inicial gratuito. Límites configurables desde administración.", "currency": "USD", "monthly_price_cents": 0, "yearly_price_cents": 0, "max_staff": 5, "max_doctors": 2, "max_patients": 250, "max_appointments_month": 500, "features": ["patient_management", "appointments", "medical_records"], "is_active": True, "sort_order": 1},
            {"code": "professional", "name": "Professional", "description": "Para clínicas en crecimiento. Configura el precio antes de habilitar la compra.", "currency": "USD", "monthly_price_cents": None, "yearly_price_cents": None, "max_staff": 20, "max_doctors": 10, "max_patients": 2500, "max_appointments_month": 5000, "features": ["patient_management", "appointments", "medical_records", "reports", "telemedicine"], "is_active": True, "sort_order": 2},
            {"code": "business", "name": "Business", "description": "Para organizaciones con varios equipos. Configura el precio antes de habilitar la compra.", "currency": "USD", "monthly_price_cents": None, "yearly_price_cents": None, "max_staff": 100, "max_doctors": 50, "max_patients": 25000, "max_appointments_month": 50000, "features": ["patient_management", "appointments", "medical_records", "reports", "telemedicine", "inventory", "insurance"], "is_active": True, "sort_order": 3},
            {"code": "enterprise", "name": "Enterprise", "description": "Plan empresarial con límites negociados y precio configurable.", "currency": "USD", "monthly_price_cents": None, "yearly_price_cents": None, "max_staff": None, "max_doctors": None, "max_patients": None, "max_appointments_month": None, "features": ["patient_management", "appointments", "medical_records", "reports", "telemedicine", "inventory", "insurance", "custom_domains", "priority_support"], "is_active": True, "sort_order": 4},
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_saas_usage_counters_tenant_id", table_name="saas_usage_counters")
    op.drop_table("saas_usage_counters")
    op.drop_index("ix_saas_invoices_subscription_id", table_name="saas_invoices")
    op.drop_index("ix_saas_invoices_tenant_id", table_name="saas_invoices")
    op.drop_table("saas_invoices")
    op.drop_index("ix_saas_subscriptions_provider_customer_id", table_name="saas_subscriptions")
    op.drop_index("ix_saas_subscriptions_status", table_name="saas_subscriptions")
    op.drop_index("ix_saas_subscriptions_tenant_id", table_name="saas_subscriptions")
    op.drop_table("saas_subscriptions")
    op.drop_index("ix_saas_plans_code", table_name="saas_plans")
    op.drop_table("saas_plans")
