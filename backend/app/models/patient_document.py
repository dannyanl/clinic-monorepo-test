from sqlalchemy import Column, DateTime, ForeignKey, Integer, LargeBinary, String, Text, func
from sqlalchemy.orm import relationship

from app.database.database import Base


class PatientDocument(Base):
    """Medical history documents uploaded by the patient themselves."""
    __tablename__ = "patient_documents"

    id = Column(Integer, primary_key=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    uploaded_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    title = Column(String(255), nullable=False)
    description = Column(Text)
    # Database is canonical for new uploads; file_path remains for legacy filesystem rows.
    file_path = Column(String(500), nullable=False)
    file_data = Column(LargeBinary, nullable=True)
    storage_backend = Column(String(16), nullable=False, default="database", server_default="database")
    file_name = Column(String(255), nullable=False)
    file_size = Column(Integer)
    mime_type = Column(String(128))
    document_date = Column(DateTime(timezone=True))
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    patient = relationship("Patient", back_populates="documents")
    appointment = relationship("Appointment")
    uploaded_by = relationship("User", foreign_keys=[uploaded_by_user_id])
