from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, Text, func
from app.database.database import Base


class PathologyCase(Base):
    __tablename__ = "pathology_cases"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    encounter_id = Column(Integer, ForeignKey("clinical_encounters.id", ondelete="RESTRICT"), nullable=False, index=True)
    clinical_order_id = Column(Integer, ForeignKey("clinical_orders.id", ondelete="SET NULL"), unique=True)
    lab_specimen_id = Column(Integer, ForeignKey("lab_specimens.id", ondelete="RESTRICT"), nullable=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True)
    accession_number = Column(String(80), nullable=False)
    case_type = Column(String(24), nullable=False)
    status = Column(String(24), nullable=False, default="received")
    priority = Column(String(16), nullable=False, default="routine")
    clinical_history = Column(Text)
    requested_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    received_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (
        CheckConstraint("case_type IN ('biopsy','cytology','histology','surgical_pathology','other')", name="ck_pathology_case_type"),
        CheckConstraint("status IN ('received','grossing','processing','slides_ready','diagnosis_pending','reported','cancelled')", name="ck_pathology_case_status"),
        CheckConstraint("priority IN ('routine','urgent','stat')", name="ck_pathology_case_priority"),
        Index("ix_pathology_cases_tenant_status_received", "tenant_id", "status", "received_at"),
        Index("ix_pathology_cases_tenant_accession", "tenant_id", "accession_number", unique=True),
    )


class PathologySpecimen(Base):
    __tablename__ = "pathology_specimens"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("pathology_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    barcode = Column(String(80), nullable=False)
    site = Column(String(160), nullable=False)
    container_label = Column(String(160))
    fixative = Column(String(80))
    condition = Column(String(24), nullable=False, default="acceptable")
    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (
        CheckConstraint("condition IN ('acceptable','compromised','rejected')", name="ck_pathology_specimen_condition"),
        Index("ix_pathology_specimens_tenant_barcode", "tenant_id", "barcode", unique=True),
    )


class PathologyEvent(Base):
    __tablename__ = "pathology_events"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("pathology_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(64), nullable=False)
    description = Column(Text, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PathologyReport(Base):
    __tablename__ = "pathology_reports"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("pathology_cases.id", ondelete="RESTRICT"), nullable=False, index=True)
    macroscopic_description = Column(Text)
    microscopic_description = Column(Text, nullable=False)
    diagnosis = Column(Text, nullable=False)
    comment = Column(Text)
    status = Column(String(16), nullable=False, default="draft")
    amendment_reason = Column(Text)
    amended_from_id = Column(Integer, ForeignKey("pathology_reports.id", ondelete="RESTRICT"))
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    signed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    signed_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (
        CheckConstraint("status IN ('draft','final','superseded')", name="ck_pathology_report_status"),
        Index("ix_pathology_reports_tenant_case_created", "tenant_id", "case_id", "created_at"),
    )
