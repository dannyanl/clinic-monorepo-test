from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, func
from app.database.database import Base


class ClinicalEncounter(Base):
    __tablename__ = "clinical_encounters"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False, index=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="RESTRICT"), nullable=True, unique=True)
    location_id = Column(Integer, ForeignKey("locations.id", ondelete="SET NULL"), nullable=True)
    encounter_type = Column(String(32), nullable=False, default="consultation")
    status = Column(String(24), nullable=False, default="draft")
    started_at = Column(DateTime(timezone=True))
    ended_at = Column(DateTime(timezone=True))
    chief_complaint = Column(Text)
    clinical_summary = Column(Text)
    assessment = Column(Text)
    treatment_plan = Column(Text)
    history_present_illness = Column(Text)
    medical_history = Column(Text)
    surgical_history = Column(Text)
    family_history = Column(Text)
    medication_history = Column(Text)
    physical_exam = Column(Text)
    patient_instructions = Column(Text)
    follow_up_plan = Column(Text)
    closed_at = Column(DateTime(timezone=True))
    closed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    follow_up_at = Column(DateTime(timezone=True))
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_clinical_encounters_tenant_patient_created", "tenant_id", "patient_id", "created_at"),
        Index("ix_clinical_encounters_tenant_status", "tenant_id", "status"),
    )


class ClinicalDiagnosis(Base):
    __tablename__ = "clinical_diagnoses"

    id = Column(Integer, primary_key=True)
    encounter_id = Column(Integer, ForeignKey("clinical_encounters.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    code_system = Column(String(16), nullable=False)
    code = Column(String(32), nullable=False)
    display = Column(String(255), nullable=False)
    is_primary = Column(Boolean, nullable=False, default=False)
    clinical_status = Column(String(24), nullable=False, default="active")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ClinicalOrder(Base):
    __tablename__ = "clinical_orders"

    id = Column(Integer, primary_key=True)
    encounter_id = Column(Integer, ForeignKey("clinical_encounters.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True)
    order_type = Column(String(24), nullable=False)
    status = Column(String(24), nullable=False, default="requested")
    priority = Column(String(16), nullable=False, default="routine")
    code = Column(String(64))
    description = Column(String(255), nullable=False)
    instructions = Column(Text)
    requested_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    due_at = Column(DateTime(timezone=True))
    result_summary = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class ClinicalProcedure(Base):
    __tablename__ = "clinical_procedures"

    id = Column(Integer, primary_key=True)
    encounter_id = Column(Integer, ForeignKey("clinical_encounters.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("clinical_orders.id", ondelete="SET NULL"))
    code = Column(String(64))
    name = Column(String(255), nullable=False)
    status = Column(String(24), nullable=False, default="planned")
    scheduled_at = Column(DateTime(timezone=True))
    performed_at = Column(DateTime(timezone=True))
    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ClinicalReferral(Base):
    __tablename__ = "clinical_referrals"

    id = Column(Integer, primary_key=True)
    encounter_id = Column(Integer, ForeignKey("clinical_encounters.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True)
    specialty_id = Column(Integer, ForeignKey("specialties.id", ondelete="SET NULL"))
    referred_to = Column(String(255))
    reason = Column(Text, nullable=False)
    urgency = Column(String(16), nullable=False, default="routine")
    status = Column(String(24), nullable=False, default="requested")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)



class ClinicalVital(Base):
    __tablename__ = "clinical_vitals"

    id = Column(Integer, primary_key=True)
    encounter_id = Column(Integer, ForeignKey("clinical_encounters.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    systolic_bp = Column(Integer)
    diastolic_bp = Column(Integer)
    heart_rate = Column(Integer)
    respiratory_rate = Column(Integer)
    temperature_c = Column(Numeric(5, 2))
    oxygen_saturation = Column(Numeric(5, 2))
    weight_kg = Column(Numeric(6, 2))
    height_cm = Column(Numeric(6, 2))
    pain_score = Column(Integer)
    notes = Column(String(500))
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    recorded_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
