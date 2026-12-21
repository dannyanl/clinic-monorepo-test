from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, func
from app.database.database import Base


class SurgicalCase(Base):
    __tablename__ = "surgical_cases"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    encounter_id = Column(Integer, ForeignKey("clinical_encounters.id", ondelete="RESTRICT"), nullable=False, unique=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="RESTRICT"))
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False)
    surgeon_id = Column(Integer, ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False)
    anesthetist_id = Column(Integer, ForeignKey("doctors.id", ondelete="RESTRICT"))
    location_id = Column(Integer, ForeignKey("locations.id", ondelete="SET NULL"))
    operating_room = Column(String(120), nullable=False)
    procedure_name = Column(String(255), nullable=False)
    procedure_code = Column(String(64))
    diagnosis = Column(Text, nullable=False)
    urgency = Column(String(16), nullable=False, default="elective")
    status = Column(String(24), nullable=False, default="planned")
    scheduled_at = Column(DateTime(timezone=True), nullable=False)
    estimated_duration_minutes = Column(Integer, nullable=False, default=60)
    preoperative_assessment = Column(Text)
    asa_class = Column(Integer)
    fasting_confirmed = Column(Boolean, nullable=False, default=False)
    allergies_reviewed = Column(Boolean, nullable=False, default=False)
    identity_site_verified = Column(Boolean, nullable=False, default=False)
    consent_confirmed_at = Column(DateTime(timezone=True))
    consent_confirmed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    anesthesia_type = Column(String(80))
    anesthesia_notes = Column(Text)
    planned_start_at = Column(DateTime(timezone=True))
    incision_at = Column(DateTime(timezone=True))
    closure_at = Column(DateTime(timezone=True))
    ended_at = Column(DateTime(timezone=True))
    operative_findings = Column(Text)
    operative_report = Column(Text)
    complications = Column(Text)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("asa_class IS NULL OR asa_class BETWEEN 1 AND 6", name="ck_surgical_case_asa"),
        CheckConstraint("estimated_duration_minutes BETWEEN 5 AND 1440", name="ck_surgical_case_duration"),
        Index("ix_surgical_cases_tenant_schedule", "tenant_id", "scheduled_at"),
        Index("ix_surgical_cases_tenant_status", "tenant_id", "status"),
        Index("ix_surgical_cases_tenant_patient", "tenant_id", "patient_id"),
    )


class SurgicalEvent(Base):
    __tablename__ = "surgical_events"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    surgical_case_id = Column(Integer, ForeignKey("surgical_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(40), nullable=False)
    description = Column(Text, nullable=False)
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class SurgicalMaterial(Base):
    __tablename__ = "surgical_materials"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    surgical_case_id = Column(Integer, ForeignKey("surgical_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    item_name = Column(String(180), nullable=False)
    quantity = Column(Numeric(10, 3), nullable=False)
    unit = Column(String(24), nullable=False, default="unit")
    lot_number = Column(String(100))
    serial_number = Column(String(100))
    notes = Column(String(500))
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (CheckConstraint("quantity > 0", name="ck_surgical_material_quantity"),)


class SurgicalRecovery(Base):
    __tablename__ = "surgical_recoveries"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    surgical_case_id = Column(Integer, ForeignKey("surgical_cases.id", ondelete="CASCADE"), nullable=False, unique=True)
    consciousness = Column(String(80))
    airway_status = Column(String(80))
    pain_score = Column(Integer)
    nausea_present = Column(Boolean, nullable=False, default=False)
    vital_signs_summary = Column(Text)
    recovery_notes = Column(Text)
    discharge_ready = Column(Boolean, nullable=False, default=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    recorded_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (CheckConstraint("pain_score IS NULL OR pain_score BETWEEN 0 AND 10", name="ck_surgical_recovery_pain"),)
