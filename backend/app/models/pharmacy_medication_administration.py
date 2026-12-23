"""Medication Administration Record (MAR/eMAR) with tenant-scoped clinical context."""
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func
from app.database.database import Base


class PharmacyMedicationAdministration(Base):
    __tablename__ = "pharmacy_medication_administrations"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_pharmacy_mar_quantity_positive"),
        CheckConstraint("status IN ('administered','held','refused','omitted','not_given')", name="ck_pharmacy_mar_status"),
        CheckConstraint("(inpatient_admission_id IS NOT NULL)::int + (emergency_visit_id IS NOT NULL)::int + (surgical_case_id IS NOT NULL)::int <= 1", name="ck_pharmacy_mar_single_context"),
        Index("ix_pharmacy_mar_tenant_patient_time", "tenant_id", "patient_id", "scheduled_for"),
        Index("ix_pharmacy_mar_tenant_prescription_item", "tenant_id", "prescription_item_id"),
    )
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    prescription_id = Column(Integer, ForeignKey("pharmacy_prescriptions.id", ondelete="RESTRICT"), nullable=False)
    prescription_item_id = Column(Integer, ForeignKey("pharmacy_prescription_items.id", ondelete="RESTRICT"), nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False)
    inpatient_admission_id = Column(Integer, ForeignKey("inpatient_admissions.id", ondelete="RESTRICT"))
    emergency_visit_id = Column(Integer, ForeignKey("emergency_visits.id", ondelete="RESTRICT"))
    surgical_case_id = Column(Integer, ForeignKey("surgical_cases.id", ondelete="RESTRICT"))
    dispense_line_id = Column(Integer, ForeignKey("pharmacy_dispense_lines.id", ondelete="RESTRICT"))
    scheduled_for = Column(DateTime(timezone=True), nullable=False)
    administered_at = Column(DateTime(timezone=True))
    status = Column(String(24), nullable=False)
    dose = Column(String(160), nullable=False)
    quantity = Column(Numeric(14, 3), nullable=False)
    route = Column(String(80))
    administration_site = Column(String(120))
    reason = Column(Text)
    notes = Column(Text)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    witness_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    client_request_id = Column(String(80))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    __table_args__ = (
        CheckConstraint("status IN ('administered','held','refused','omitted','not_given')", name="ck_pharmacy_mar_status"),
        CheckConstraint("(CASE WHEN inpatient_admission_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN emergency_visit_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN surgical_case_id IS NOT NULL THEN 1 ELSE 0 END) <= 1", name="ck_pharmacy_mar_single_context"),
        CheckConstraint("(status = 'administered' AND administered_at IS NOT NULL) OR (status <> 'administered' AND administered_at IS NULL)", name="ck_pharmacy_mar_administered_time"),
        Index("ix_pharmacy_mar_tenant_patient_time", "tenant_id", "patient_id", "scheduled_for"),
        Index("ix_pharmacy_mar_tenant_prescription_item", "tenant_id", "prescription_item_id"),
        UniqueConstraint("tenant_id", "client_request_id", name="uq_pharmacy_mar_idempotency"),
    )
