from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, func, true

from app.database.database import Base


class ClinicService(Base):
    __tablename__ = "clinic_services"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    description = Column(Text)
    category = Column(String(80), nullable=False, server_default="general")
    duration_minutes = Column(Integer, nullable=False, server_default="30")
    price = Column(Numeric(12, 2), nullable=False, server_default="0")
    currency = Column(String(8), nullable=False, server_default="USD")
    # Use a SQL boolean literal, not a quoted string. SQLite otherwise stores
    # the text "true", which SQLAlchemy reads as True but cannot match with IS 1.
    is_active = Column(Boolean, nullable=False, server_default=true())
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        CheckConstraint("duration_minutes BETWEEN 5 AND 1440", name="ck_clinic_service_duration"),
        CheckConstraint("price >= 0", name="ck_clinic_service_price"),
        Index("ix_clinic_services_tenant_active", "tenant_id", "is_active"),
    )
