from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, Text, func
from app.database.database import Base


class EmergencyVisit(Base):
    __tablename__ = "emergency_visits"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    encounter_id = Column(Integer, ForeignKey("clinical_encounters.id", ondelete="RESTRICT"), nullable=False, unique=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True)
    triage_system = Column(String(80), nullable=False)
    acuity = Column(Integer, nullable=False)
    status = Column(String(24), nullable=False, default="waiting")
    chief_complaint = Column(Text, nullable=False)
    triage_notes = Column(Text)
    arrival_at = Column(DateTime(timezone=True), nullable=False)
    triaged_at = Column(DateTime(timezone=True))
    triaged_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    assigned_doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"))
    started_at = Column(DateTime(timezone=True))
    disposition = Column(String(24))
    disposition_notes = Column(Text)
    closed_at = Column(DateTime(timezone=True))
    closed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (
        CheckConstraint("acuity BETWEEN 1 AND 5", name="ck_emergency_visit_acuity"),
        CheckConstraint("status IN ('waiting','in_treatment','observation','resolved')", name="ck_emergency_visit_status"),
        CheckConstraint("disposition IS NULL OR disposition IN ('home','admitted','surgery','transferred','left_without_being_seen')", name="ck_emergency_visit_disposition"),
        Index("ix_emergency_visits_tenant_queue", "tenant_id", "status", "acuity", "arrival_at"),
        Index("ix_emergency_visits_tenant_patient", "tenant_id", "patient_id"),
    )


class EmergencyEvent(Base):
    __tablename__ = "emergency_events"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_id = Column(Integer, ForeignKey("emergency_visits.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(32), nullable=False)
    description = Column(Text, nullable=False)
    acuity = Column(Integer)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (
        CheckConstraint("acuity IS NULL OR acuity BETWEEN 1 AND 5", name="ck_emergency_event_acuity"),
        CheckConstraint("event_type IN ('triage','reassessment','treatment','observation','handoff','disposition')", name="ck_emergency_event_type"),
        Index("ix_emergency_events_visit_time", "tenant_id", "visit_id", "occurred_at"),
    )
