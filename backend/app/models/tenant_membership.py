from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from app.database.database import Base


class TenantMembership(Base):
    """Invitation or accepted staff membership in an additional clinic."""
    __tablename__ = "tenant_memberships"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(32), nullable=False)
    status = Column(String(16), nullable=False, default="pending", server_default="pending")
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    revoked_at = Column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_tenant_membership_tenant_user"),
        CheckConstraint("role IN ('doctor', 'receptionist', 'nurse', 'pharmacist')", name="ck_tenant_memberships_staff_role"),
        CheckConstraint("status IN ('pending', 'active', 'revoked')", name="ck_tenant_memberships_status"),
    )
