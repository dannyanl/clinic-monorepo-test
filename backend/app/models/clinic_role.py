from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from app.database.database import Base


class ClinicRole(Base):
    """Tenant-defined roles (custom) and overrides for base roles."""
    __tablename__ = "clinic_roles"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    is_active = Column(Boolean, nullable=False, default=True)
    role_key = Column(String(32))  # base-role key ("doctor"|"receptionist"|"nurse"|"pharmacist") for system-role overrides, NULL for custom roles
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    permissions = relationship("RolePermission", back_populates="role", cascade="all, delete-orphan")
    users = relationship("User", back_populates="clinic_role")


class RolePermission(Base):
    """Granular permission assigned to a ClinicRole."""
    __tablename__ = "role_permissions"

    id = Column(Integer, primary_key=True)
    role_id = Column(Integer, ForeignKey("clinic_roles.id", ondelete="CASCADE"), nullable=False, index=True)
    resource = Column(String(64), nullable=False)   # e.g. 'patients', 'inventory', 'reports'
    can_read = Column(Boolean, nullable=False, default=False)
    can_write = Column(Boolean, nullable=False, default=False)
    can_delete = Column(Boolean, nullable=False, default=False)
    can_export = Column(Boolean, nullable=False, default=False)

    role = relationship("ClinicRole", back_populates="permissions")
