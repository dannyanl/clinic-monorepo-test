from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, func

from app.database.database import Base


class ReminderPolicy(Base):
    __tablename__ = "reminder_policies"

    id = Column(Integer, primary_key=True)
    # NULL is retained only for legacy global policies; the scheduler ignores them.
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(120), nullable=False, default="default")
    hours_before = Column(Integer, nullable=False, default=24)
    channels = Column(String(64), nullable=False, default="email")
    enabled = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)


class ReminderDelivery(Base):
    __tablename__ = "reminder_deliveries"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="CASCADE"), nullable=False, index=True)
    policy_id = Column(Integer, ForeignKey("reminder_policies.id", ondelete="CASCADE"), nullable=False)
    channel = Column(String(16), nullable=False)
    status = Column(String(16), nullable=False, default="pending")
    attempted_at = Column(DateTime(timezone=True))
    sent_at = Column(DateTime(timezone=True))
    error = Column(String(500))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("appointment_id", "policy_id", "channel", name="uq_reminder_delivery_appointment_policy_channel"),
    )


class NoShowEvent(Base):
    __tablename__ = "no_show_events"

    id = Column(Integer, primary_key=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="CASCADE"), nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    fee_charged = Column(Numeric(10, 2), nullable=False, default=0)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
