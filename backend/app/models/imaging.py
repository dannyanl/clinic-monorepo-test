from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from app.database.database import Base


class ImagingModality(Base):
    __tablename__ = "imaging_modalities"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    code = Column(String(40), nullable=False)
    name = Column(String(120), nullable=False)
    description = Column(Text)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_imaging_modality_tenant_code"),)


class ImagingStudy(Base):
    __tablename__ = "imaging_studies"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    encounter_id = Column(Integer, ForeignKey("clinical_encounters.id", ondelete="RESTRICT"), nullable=False, index=True)
    clinical_order_id = Column(Integer, ForeignKey("clinical_orders.id", ondelete="SET NULL"), unique=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True)
    modality_id = Column(Integer, ForeignKey("imaging_modalities.id", ondelete="RESTRICT"), nullable=False)
    study_name = Column(String(255), nullable=False)
    body_site = Column(String(120), nullable=False)
    laterality = Column(String(16))
    priority = Column(String(16), nullable=False, default="routine")
    status = Column(String(24), nullable=False, default="requested")
    instructions = Column(Text)
    scheduled_at = Column(DateTime(timezone=True))
    room = Column(String(120))
    estimated_duration_minutes = Column(Integer, nullable=False, default=30)
    performed_at = Column(DateTime(timezone=True))
    performed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    requested_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (
        CheckConstraint("priority IN ('routine','urgent','stat')", name="ck_imaging_study_priority"),
        CheckConstraint("status IN ('requested','scheduled','in_progress','performed','reported','cancelled')", name="ck_imaging_study_status"),
        CheckConstraint("laterality IS NULL OR laterality IN ('left','right','bilateral','not_applicable')", name="ck_imaging_study_laterality"),
        CheckConstraint("estimated_duration_minutes BETWEEN 5 AND 720", name="ck_imaging_study_duration"),
        Index("ix_imaging_studies_tenant_status_schedule", "tenant_id", "status", "scheduled_at"),
        Index("ix_imaging_studies_tenant_patient", "tenant_id", "patient_id"),
    )


class ImagingReport(Base):
    __tablename__ = "imaging_reports"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    study_id = Column(Integer, ForeignKey("imaging_studies.id", ondelete="RESTRICT"), nullable=False, index=True)
    findings = Column(Text, nullable=False)
    impression = Column(Text, nullable=False)
    recommendations = Column(Text)
    status = Column(String(16), nullable=False, default="draft")
    amendment_reason = Column(Text)
    amended_from_id = Column(Integer, ForeignKey("imaging_reports.id", ondelete="RESTRICT"))
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    signed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    signed_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (
        CheckConstraint("status IN ('draft','final','superseded')", name="ck_imaging_report_status"),
        Index("ix_imaging_reports_tenant_study_created", "tenant_id", "study_id", "created_at"),
    )


class ImagingEvent(Base):
    __tablename__ = "imaging_events"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    study_id = Column(Integer, ForeignKey("imaging_studies.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(64), nullable=False)
    description = Column(Text, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ImagingAttachment(Base):
    __tablename__ = "imaging_attachments"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    study_id = Column(Integer, ForeignKey("imaging_studies.id", ondelete="RESTRICT"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    content_type = Column(String(120), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    storage_path = Column(Text, nullable=False)
    uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
