from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from app.database.database import Base


class TenantMembership(Base):
    """Explicit staff membership in an additional clinic tenant."""
    __tablename__ = "tenant_memberships"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(32), nullable=False)
    status = Column(String(16), nullable=False, default="active", server_default="active")
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    revoked_at = Column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", name="uq_tenant_membership_tenant_user"),)
