"""Electronic prescriptions, pharmacist reviews and dispensing records."""
from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from app.database.database import Base


class PharmacyPrescription(Base):
    __tablename__ = "pharmacy_prescriptions"
    __table_args__ = (UniqueConstraint("tenant_id", "prescription_number", name="uq_pharmacy_rx_tenant_number"),)
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    prescription_number = Column(String(64), nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True)
    medical_record_id = Column(Integer, ForeignKey("medical_records.id", ondelete="RESTRICT"))
    prescriber_id = Column(Integer, ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False)
    status = Column(String(24), nullable=False, default="issued", server_default="issued")
    issued_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    valid_until = Column(Date)
    notes = Column(Text)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PharmacyPrescriptionItem(Base):
    __tablename__ = "pharmacy_prescription_items"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    prescription_id = Column(Integer, ForeignKey("pharmacy_prescriptions.id", ondelete="RESTRICT"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("pharmacy_products.id", ondelete="RESTRICT"), nullable=False)
    dosage = Column(String(160), nullable=False)
    route = Column(String(80))
    frequency = Column(String(160), nullable=False)
    duration_days = Column(Integer)
    quantity_prescribed = Column(Numeric(14,3), nullable=False)
    quantity_dispensed = Column(Numeric(14,3), nullable=False, default=0, server_default="0")
    refills_allowed = Column(Integer, nullable=False, default=0, server_default="0")
    refills_used = Column(Integer, nullable=False, default=0, server_default="0")
    instructions = Column(Text)


class PharmacyInteractionRule(Base):
    __tablename__ = "pharmacy_interaction_rules"
    __table_args__ = (UniqueConstraint("tenant_id", "ingredient_pair", name="uq_pharmacy_interaction_tenant_pair"),)
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    ingredient_pair = Column(String(512), nullable=False)
    ingredient_a = Column(String(255), nullable=False)
    ingredient_b = Column(String(255), nullable=False)
    severity = Column(String(24), nullable=False)
    clinical_note = Column(Text, nullable=False)
    source_reference = Column(String(500), nullable=False)
    is_active = Column(Integer, nullable=False, default=1, server_default="1")
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PharmacyPrescriptionReview(Base):
    __tablename__ = "pharmacy_prescription_reviews"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    prescription_id = Column(Integer, ForeignKey("pharmacy_prescriptions.id", ondelete="RESTRICT"), nullable=False, index=True)
    reviewer_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    status = Column(String(32), nullable=False)
    findings_json = Column(Text, nullable=False)
    review_context_hash = Column(String(64), nullable=False)
    acknowledged_warnings = Column(Integer, nullable=False, default=0, server_default="0")
    override_note = Column(Text)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PharmacyDispense(Base):
    __tablename__ = "pharmacy_dispenses"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    prescription_id = Column(Integer, ForeignKey("pharmacy_prescriptions.id", ondelete="RESTRICT"), nullable=False, index=True)
    warehouse_id = Column(Integer, ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False)
    dispensed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    status = Column(String(24), nullable=False, default="completed", server_default="completed")
    notes = Column(Text)
    dispensed_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PharmacyDispenseLine(Base):
    __tablename__ = "pharmacy_dispense_lines"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    dispense_id = Column(Integer, ForeignKey("pharmacy_dispenses.id", ondelete="RESTRICT"), nullable=False, index=True)
    prescription_item_id = Column(Integer, ForeignKey("pharmacy_prescription_items.id", ondelete="RESTRICT"), nullable=False)
    batch_id = Column(Integer, ForeignKey("pharmacy_batches.id", ondelete="RESTRICT"), nullable=False)
    quantity = Column(Numeric(14,3), nullable=False)
