from sqlalchemy import CheckConstraint, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import relationship
from app.database.database import Base

class ClinicInvoice(Base):
    __tablename__ = "clinic_invoices"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True)
    invoice_number = Column(String(48), nullable=False)
    currency = Column(String(3), nullable=False, default="USD")
    status = Column(String(24), nullable=False, default="issued", index=True)
    subtotal = Column(Numeric(12, 2), nullable=False)
    tax_total = Column(Numeric(12, 2), nullable=False, default=0)
    discount_total = Column(Numeric(12, 2), nullable=False, default=0)
    total = Column(Numeric(12, 2), nullable=False)
    amount_paid = Column(Numeric(12, 2), nullable=False, default=0)
    issue_date = Column(Date, nullable=False)
    due_date = Column(Date)
    notes = Column(Text)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    patient = relationship("Patient")
    appointment = relationship("Appointment")
    items = relationship("ClinicInvoiceItem", back_populates="invoice", cascade="all, delete-orphan")
    payments = relationship("ClinicInvoicePayment", back_populates="invoice", cascade="all, delete-orphan")
    claims = relationship("InsuranceClaim", back_populates="invoice", cascade="all, delete-orphan")
    __table_args__ = (
        UniqueConstraint("tenant_id", "invoice_number", name="uq_clinic_invoice_tenant_number"),
        CheckConstraint("subtotal >= 0 AND tax_total >= 0 AND discount_total >= 0 AND total >= 0 AND amount_paid >= 0", name="ck_clinic_invoice_nonnegative"),
        CheckConstraint("amount_paid <= total", name="ck_clinic_invoice_paid_lte_total"),
        CheckConstraint("status IN ('draft','issued','partially_paid','paid','overdue','void')", name="ck_clinic_invoice_status"),
    )

class ClinicInvoiceItem(Base):
    __tablename__ = "clinic_invoice_items"
    id = Column(Integer, primary_key=True)
    invoice_id = Column(Integer, ForeignKey("clinic_invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    description = Column(String(255), nullable=False)
    quantity = Column(Numeric(10, 2), nullable=False, default=1)
    unit_price = Column(Numeric(12, 2), nullable=False)
    tax_rate = Column(Numeric(5, 2), nullable=False, default=0)
    line_subtotal = Column(Numeric(12, 2), nullable=False)
    line_tax = Column(Numeric(12, 2), nullable=False)
    line_total = Column(Numeric(12, 2), nullable=False)
    invoice = relationship("ClinicInvoice", back_populates="items")
    __table_args__ = (CheckConstraint("quantity > 0 AND unit_price >= 0 AND tax_rate >= 0 AND tax_rate <= 100", name="ck_clinic_invoice_item_values"),)

class ClinicInvoicePayment(Base):
    __tablename__ = "clinic_invoice_payments"
    id = Column(Integer, primary_key=True)
    invoice_id = Column(Integer, ForeignKey("clinic_invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(3), nullable=False)
    method = Column(String(32), nullable=False, default="cash")
    reference = Column(String(120))
    received_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    received_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    invoice = relationship("ClinicInvoice", back_populates="payments")
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_clinic_invoice_payment_positive"),
        CheckConstraint("method IN ('cash','card','bank_transfer','insurance','online','other')", name="ck_clinic_invoice_payment_method"),
    )

class InsuranceClaim(Base):
    __tablename__ = "insurance_claims"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = Column(Integer, ForeignKey("clinic_invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_insurance_id = Column(Integer, ForeignKey("patient_insurances.id", ondelete="RESTRICT"), nullable=False)
    claim_number = Column(String(64), nullable=False)
    status = Column(String(24), nullable=False, default="draft", index=True)
    amount_claimed = Column(Numeric(12, 2), nullable=False)
    amount_approved = Column(Numeric(12, 2), nullable=False, default=0)
    payer_reference = Column(String(120))
    response_notes = Column(Text)
    submitted_at = Column(DateTime(timezone=True))
    resolved_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    invoice = relationship("ClinicInvoice", back_populates="claims")
    patient_insurance = relationship("PatientInsurance")
    __table_args__ = (
        UniqueConstraint("tenant_id", "claim_number", name="uq_insurance_claim_tenant_number"),
        CheckConstraint("amount_claimed > 0 AND amount_approved >= 0 AND amount_approved <= amount_claimed", name="ck_insurance_claim_amounts"),
        CheckConstraint("status IN ('draft','submitted','accepted','partially_approved','rejected','paid','cancelled')", name="ck_insurance_claim_status"),
    )
