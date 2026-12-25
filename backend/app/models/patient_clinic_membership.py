from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import relationship

from app.database.database import Base


class PatientClinicMembership(Base):
    """A patient's explicit or network-derived relationship with a clinic.

    This grants access to the shared demographic identity only. Clinical records
    remain tenant-scoped and are not shared by this membership.
    """
    __tablename__ = "patient_clinic_memberships"

    id = Column(Integer, primary_key=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(16), nullable=False, default="active", server_default="active")
    source = Column(String(24), nullable=False, default="home", server_default="home")
    is_primary = Column(Boolean, nullable=False, default=False, server_default="false")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    consented_at = Column(DateTime(timezone=True))
    revoked_at = Column(DateTime(timezone=True))

    patient = relationship("Patient", back_populates="clinic_memberships")
    tenant = relationship("Tenant")

    __table_args__ = (
        UniqueConstraint("patient_id", "tenant_id", name="uq_patient_clinic_membership"),
        CheckConstraint("status IN ('active', 'revoked')", name="ck_patient_clinic_membership_status"),
        CheckConstraint("source IN ('home', 'network', 'patient_opt_in')", name="ck_patient_clinic_membership_source"),
    )
