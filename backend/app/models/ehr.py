import uuid as _uuid

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from app.database.database import Base


class MedicalRecord(Base):
    __tablename__ = "medical_records"

    id = Column(Integer, primary_key=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), unique=True)
    chief_complaint = Column(String(255))
    diagnosis = Column(Text)
    # ICD-10 / ICD-11 international disease classification codes
    icd10_code = Column(String(16))
    icd11_code = Column(String(16))
    systolic_bp_mm_hg = Column(Integer)
    diastolic_bp_mm_hg = Column(Integer)
    heart_rate_bpm = Column(Integer)
    respiratory_rate_min = Column(Integer)
    temperature_celsius = Column(Float)
    oxygen_saturation_pct = Column(Float)
    weight_kg = Column(Float)
    height_cm = Column(Float)
    treatment_plan = Column(Text)
    notes = Column(Text)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    patient = relationship("Patient", back_populates="medical_records")
    doctor = relationship("Doctor")
    appointment = relationship("Appointment", back_populates="medical_record")
    prescriptions = relationship("Prescription", back_populates="record", cascade="all, delete-orphan")

    @property
    def bmi(self) -> float | None:
        if self.weight_kg is None or self.height_cm is None or self.height_cm <= 0:
            return None
        height_m = self.height_cm / 100
        return round(self.weight_kg / (height_m * height_m), 1)
    attachments = relationship("Attachment", back_populates="record", cascade="all, delete-orphan")


class Prescription(Base):
    __tablename__ = "prescriptions"

    id = Column(Integer, primary_key=True)
    record_id = Column(Integer, ForeignKey("medical_records.id", ondelete="CASCADE"), nullable=False)
    drug = Column(String(255), nullable=False)
    dosage = Column(String(120))
    frequency = Column(String(120))
    duration = Column(String(120))
    instructions = Column(Text)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    record = relationship("MedicalRecord", back_populates="prescriptions")


class Attachment(Base):
    __tablename__ = "attachments"

    id = Column(Integer, primary_key=True)
    record_id = Column(Integer, ForeignKey("medical_records.id", ondelete="CASCADE"))
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    filename = Column(String(255), nullable=False)
    content_type = Column(String(120))
    size_bytes = Column(Integer)
    storage_path = Column(String(500), nullable=False)
    uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    record = relationship("MedicalRecord", back_populates="attachments")


def _new_serial() -> str:
    """Generate a short unique serial for certificates: CERT-XXXXXXXX."""
    return "CERT-" + _uuid.uuid4().hex[:8].upper()


class MedicalCertificate(Base):
    """
    Official medical certificate issued by a doctor after a consultation.
    Types: work fitness, sick leave, sport, study, travel, disability, other.
    """
    __tablename__ = "medical_certificates"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), index=True, nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"))

    certificate_type = Column(String(64), nullable=False, default="work")
    purpose = Column(String(255))
    content = Column(Text, nullable=False)          # Full text body of the certificate
    valid_days = Column(Integer)                     # How many days it's valid
    serial_number = Column(String(32), unique=True, nullable=False, default=_new_serial)
    is_revoked = Column(Boolean, nullable=False, default=False)

    issued_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    patient = relationship("Patient")
    doctor = relationship("Doctor")
    appointment = relationship("Appointment")
