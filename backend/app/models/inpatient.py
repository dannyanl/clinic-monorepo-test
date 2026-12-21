from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, Text, func
from app.database.database import Base


class InpatientUnit(Base):
    __tablename__ = "inpatient_units"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id", ondelete="SET NULL"))
    name = Column(String(120), nullable=False)
    unit_type = Column(String(24), nullable=False, default="general")
    description = Column(String(500))
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        Index("uq_inpatient_unit_tenant_name", "tenant_id", "name", unique=True),
        CheckConstraint("unit_type IN ('general','icu','step_down','pediatric','maternity','emergency','other')", name="ck_inpatient_unit_type"),
    )


class InpatientBed(Base):
    __tablename__ = "inpatient_beds"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    unit_id = Column(Integer, ForeignKey("inpatient_units.id", ondelete="RESTRICT"), nullable=False, index=True)
    bed_label = Column(String(40), nullable=False)
    bed_type = Column(String(24), nullable=False, default="standard")
    status = Column(String(20), nullable=False, default="available")
    notes = Column(String(500))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        Index("uq_inpatient_bed_tenant_label", "tenant_id", "unit_id", "bed_label", unique=True),
        CheckConstraint("bed_type IN ('standard','isolation','icu','pediatric','maternity','other')", name="ck_inpatient_bed_type"),
        CheckConstraint("status IN ('available','maintenance','blocked')", name="ck_inpatient_bed_status"),
    )


class InpatientAdmission(Base):
    __tablename__ = "inpatient_admissions"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    encounter_id = Column(Integer, ForeignKey("clinical_encounters.id", ondelete="RESTRICT"), nullable=False, unique=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True)
    attending_doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False)
    current_bed_id = Column(Integer, ForeignKey("inpatient_beds.id", ondelete="RESTRICT"), nullable=False)
    admission_reason = Column(Text, nullable=False)
    priority = Column(String(16), nullable=False, default="routine")
    status = Column(String(20), nullable=False, default="admitted")
    admitted_at = Column(DateTime(timezone=True), nullable=False)
    discharge_summary = Column(Text)
    discharge_condition = Column(String(40))
    discharge_instructions = Column(Text)
    discharged_at = Column(DateTime(timezone=True))
    discharged_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_inpatient_admissions_tenant_status", "tenant_id", "status"),
        Index("ix_inpatient_admissions_tenant_patient", "tenant_id", "patient_id"),
        Index("ix_inpatient_admissions_tenant_bed_status", "tenant_id", "current_bed_id", "status"),
        Index("uq_inpatient_one_active_admission_per_patient", "tenant_id", "patient_id", unique=True,
              postgresql_where=(status == "admitted"), sqlite_where=(status == "admitted")),
        CheckConstraint("priority IN ('routine','urgent','stat')", name="ck_inpatient_admission_priority"),
        CheckConstraint("status IN ('admitted','discharged')", name="ck_inpatient_admission_status"),
    )


class InpatientTransfer(Base):
    __tablename__ = "inpatient_transfers"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    admission_id = Column(Integer, ForeignKey("inpatient_admissions.id", ondelete="CASCADE"), nullable=False, index=True)
    from_bed_id = Column(Integer, ForeignKey("inpatient_beds.id", ondelete="RESTRICT"), nullable=False)
    to_bed_id = Column(Integer, ForeignKey("inpatient_beds.id", ondelete="RESTRICT"), nullable=False)
    reason = Column(Text, nullable=False)
    transferred_at = Column(DateTime(timezone=True), nullable=False)
    transferred_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class NursingNote(Base):
    __tablename__ = "nursing_notes"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    admission_id = Column(Integer, ForeignKey("inpatient_admissions.id", ondelete="CASCADE"), nullable=False, index=True)
    note_type = Column(String(24), nullable=False, default="progress")
    shift = Column(String(16))
    note = Column(Text, nullable=False)
    observations = Column(Text)
    pain_score = Column(Integer)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    recorded_at = Column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        CheckConstraint("note_type IN ('admission','progress','medication','handover','incident','other')", name="ck_nursing_note_type"),
        CheckConstraint("pain_score IS NULL OR pain_score BETWEEN 0 AND 10", name="ck_nursing_note_pain"),
        Index("ix_nursing_notes_tenant_admission_time", "tenant_id", "admission_id", "recorded_at"),
    )
