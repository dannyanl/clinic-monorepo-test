from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from app.database.database import Base


class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True)
    slug = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(160), nullable=False)
    plan = Column(String(32), nullable=False, default="starter")
    status = Column(String(32), nullable=False, default="active")
    onboarding_completed = Column(Boolean, nullable=False, default=True, server_default="true")
    contact_email = Column(String(255))
    custom_domain = Column(String(255), unique=True)
    trial_ends_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    deletion_requested_at = Column(DateTime(timezone=True), nullable=True)
    deletion_requested_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    deletion_reason = Column(Text, nullable=True)

    # Internationalization per tenant
    timezone = Column(String(64), nullable=False, server_default="UTC")
    default_currency = Column(String(8), nullable=False, server_default="USD")
    pharmacy_jurisdiction_code = Column(String(8))
    default_lang = Column(String(8), nullable=False, server_default="en")

    # Branding
    branding_logo_url = Column(String(500))
    branding_primary_color = Column(String(16))
    branding_support_email = Column(String(255))

    # Feature flags
    telemedicine_enabled = Column(Boolean, nullable=False, server_default="true")
    inventory_enabled = Column(Boolean, nullable=False, server_default="true")
    insurance_enabled = Column(Boolean, nullable=False, server_default="true")
    # Clinical PHI transmission is a separate, clinic-specific opt-in. Defaults to off.
    ai_phi_enabled = Column(Boolean, nullable=False, server_default="false")

    # Physical location of the clinic
    address_line = Column(String(500))
    latitude = Column(Float)
    longitude = Column(Float)
    city = Column(String(120))
    country = Column(String(80))
    phone = Column(String(40))

    # Multi-clinic network grouping
    network_id = Column(Integer, ForeignKey("tenant_networks.id", ondelete="SET NULL"), index=True)

    network = relationship("TenantNetwork", back_populates="tenants")
