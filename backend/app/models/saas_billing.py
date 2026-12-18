from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import relationship

from app.database.database import Base


class SaaSPlan(Base):
    __tablename__ = "saas_plans"

    id = Column(Integer, primary_key=True)
    code = Column(String(32), nullable=False, unique=True, index=True)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    currency = Column(String(8), nullable=False, server_default="USD")
    monthly_price_cents = Column(Integer)
    yearly_price_cents = Column(Integer)
    max_staff = Column(Integer)
    max_doctors = Column(Integer)
    max_patients = Column(Integer)
    max_appointments_month = Column(Integer)
    features = Column(JSON, nullable=False, default=list)
    is_active = Column(Boolean, nullable=False, default=True, server_default="true")
    sort_order = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class SaaSSubscription(Base):
    __tablename__ = "saas_subscriptions"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    plan_id = Column(Integer, ForeignKey("saas_plans.id", ondelete="RESTRICT"), nullable=False)
    provider = Column(String(32), nullable=False, server_default="stripe")
    status = Column(String(32), nullable=False, server_default="incomplete", index=True)
    billing_interval = Column(String(16), nullable=False)
    plan_code_snapshot = Column(String(32))
    plan_name_snapshot = Column(String(100))
    currency = Column(String(8), nullable=False, server_default="USD")
    unit_amount_cents = Column(Integer)
    last_event_created = Column(Integer)
    provider_customer_id = Column(String(255), index=True)
    provider_subscription_id = Column(String(255), unique=True)
    checkout_session_id = Column(String(255), unique=True)
    current_period_start = Column(DateTime(timezone=True))
    current_period_end = Column(DateTime(timezone=True))
    trial_ends_at = Column(DateTime(timezone=True))
    cancel_at_period_end = Column(Boolean, nullable=False, default=False, server_default="false")
    canceled_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    plan = relationship("SaaSPlan")


class SaaSInvoice(Base):
    __tablename__ = "saas_invoices"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    subscription_id = Column(Integer, ForeignKey("saas_subscriptions.id", ondelete="SET NULL"), index=True)
    provider_invoice_id = Column(String(255), nullable=False, unique=True)
    invoice_number = Column(String(128))
    status = Column(String(32), nullable=False)
    amount_due_cents = Column(Integer, nullable=False, default=0)
    amount_paid_cents = Column(Integer, nullable=False, default=0)
    currency = Column(String(8), nullable=False, server_default="USD")
    hosted_invoice_url = Column(String(1000))
    invoice_pdf_url = Column(String(1000))
    period_start = Column(DateTime(timezone=True))
    period_end = Column(DateTime(timezone=True))
    due_at = Column(DateTime(timezone=True))
    paid_at = Column(DateTime(timezone=True))
    last_event_created = Column(Integer)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class SaaSUsageCounter(Base):
    __tablename__ = "saas_usage_counters"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    metric = Column(String(64), nullable=False)
    period_start = Column(DateTime(timezone=True), nullable=False)
    period_end = Column(DateTime(timezone=True), nullable=False)
    quantity = Column(Integer, nullable=False, default=0, server_default="0")
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("tenant_id", "metric", "period_start", name="uq_saas_usage_tenant_metric_period"),
    )
