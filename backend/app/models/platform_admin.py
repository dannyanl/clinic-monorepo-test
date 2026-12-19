from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, JSON, String, Text, func

from app.database.database import Base


class SupportTicket(Base):
    __tablename__ = "support_tickets"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="SET NULL"), index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True)
    assigned_to_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True)
    subject = Column(String(180), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(32), nullable=False, server_default="general")
    priority = Column(String(16), nullable=False, server_default="normal")
    status = Column(String(24), nullable=False, server_default="open", index=True)
    messages = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        CheckConstraint("category IN ('general','billing','technical','security','account')", name="ck_support_ticket_category"),
        CheckConstraint("priority IN ('low','normal','high','urgent')", name="ck_support_ticket_priority"),
        CheckConstraint("status IN ('open','in_progress','waiting_user','resolved','closed')", name="ck_support_ticket_status"),
        Index("ix_support_tickets_status_updated", "status", "updated_at"),
    )


class PlatformSetting(Base):
    __tablename__ = "platform_settings"

    id = Column(Integer, primary_key=True)
    key = Column(String(80), nullable=False, unique=True)
    value = Column(JSON, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
