"""Pharmacy point-of-sale, cash sessions, payments and returns."""
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from app.database.database import Base


class PharmacyCashSession(Base):
    __tablename__ = "pharmacy_cash_sessions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "session_number", name="uq_pharmacy_cash_session_number"),
        CheckConstraint("status IN ('open','closed')", name="ck_pharmacy_cash_session_status"),
        CheckConstraint("opening_amount >= 0 AND closing_amount >= 0", name="ck_pharmacy_cash_session_amounts"),
    )
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    warehouse_id = Column(Integer, ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False)
    session_number = Column(String(64), nullable=False)
    status = Column(String(16), nullable=False, default="open", server_default="open")
    currency = Column(String(3), nullable=False)
    opening_amount = Column(Numeric(14, 2), nullable=False, default=0, server_default="0")
    closing_amount = Column(Numeric(14, 2), nullable=False, default=0, server_default="0")
    opened_by_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    closed_by_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"))
    opened_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    closed_at = Column(DateTime(timezone=True))
    closing_notes = Column(Text)


class PharmacySale(Base):
    __tablename__ = "pharmacy_sales"
    __table_args__ = (
        UniqueConstraint("tenant_id", "sale_number", name="uq_pharmacy_sale_number"),
        UniqueConstraint("tenant_id", "client_request_id", name="uq_pharmacy_sale_idempotency"),
        CheckConstraint("subtotal >= 0 AND tax_total >= 0 AND discount_total >= 0 AND total >= 0 AND amount_paid >= 0 AND amount_paid <= total", name="ck_pharmacy_sale_amounts"),
        CheckConstraint("status IN ('paid','partially_refunded','refunded','void')", name="ck_pharmacy_sale_status"),
    )
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    warehouse_id = Column(Integer, ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False)
    cash_session_id = Column(Integer, ForeignKey("pharmacy_cash_sessions.id", ondelete="RESTRICT"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"))
    sale_number = Column(String(64), nullable=False)
    currency = Column(String(3), nullable=False)
    status = Column(String(24), nullable=False, default="paid", server_default="paid")
    subtotal = Column(Numeric(14, 2), nullable=False)
    tax_total = Column(Numeric(14, 2), nullable=False, default=0, server_default="0")
    discount_total = Column(Numeric(14, 2), nullable=False, default=0, server_default="0")
    total = Column(Numeric(14, 2), nullable=False)
    amount_paid = Column(Numeric(14, 2), nullable=False)
    customer_name = Column(String(180))
    customer_reference = Column(String(100))
    notes = Column(Text)
    client_request_id = Column(String(80))
    cashier_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PharmacySaleLine(Base):
    __tablename__ = "pharmacy_sale_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0 AND unit_price >= 0 AND tax_rate >= 0 AND tax_rate <= 100", name="ck_pharmacy_sale_line_values"),
        CheckConstraint("returned_quantity >= 0 AND returned_quantity <= quantity", name="ck_pharmacy_sale_line_returned"),
    )
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    sale_id = Column(Integer, ForeignKey("pharmacy_sales.id", ondelete="RESTRICT"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("pharmacy_products.id", ondelete="RESTRICT"), nullable=False)
    batch_id = Column(Integer, ForeignKey("pharmacy_batches.id", ondelete="RESTRICT"), nullable=False)
    product_name = Column(String(180), nullable=False)
    sku = Column(String(64), nullable=False)
    quantity = Column(Numeric(14, 3), nullable=False)
    returned_quantity = Column(Numeric(14, 3), nullable=False, default=0, server_default="0")
    unit_price = Column(Numeric(14, 4), nullable=False)
    unit_cost = Column(Numeric(14, 4), nullable=False, default=0, server_default="0")
    tax_rate = Column(Numeric(5, 2), nullable=False, default=0, server_default="0")
    line_subtotal = Column(Numeric(14, 2), nullable=False)
    line_cost = Column(Numeric(14, 2), nullable=False, default=0, server_default="0")
    line_tax = Column(Numeric(14, 2), nullable=False)
    line_total = Column(Numeric(14, 2), nullable=False)


class PharmacySalePayment(Base):
    __tablename__ = "pharmacy_sale_payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_pharmacy_sale_payment_positive"),
        CheckConstraint("method IN ('cash','card','bank_transfer','online','other')", name="ck_pharmacy_sale_payment_method"),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_pharmacy_sale_payment_idempotency"),
    )
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    sale_id = Column(Integer, ForeignKey("pharmacy_sales.id", ondelete="RESTRICT"), nullable=False, index=True)
    cash_session_id = Column(Integer, ForeignKey("pharmacy_cash_sessions.id", ondelete="RESTRICT"), nullable=False)
    amount = Column(Numeric(14, 2), nullable=False)
    currency = Column(String(3), nullable=False)
    method = Column(String(24), nullable=False)
    reference = Column(String(160))
    idempotency_key = Column(String(80))
    received_by_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    received_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PharmacySaleReturn(Base):
    __tablename__ = "pharmacy_sale_returns"
    __table_args__ = (
        UniqueConstraint("tenant_id", "return_number", name="uq_pharmacy_sale_return_number"),
        UniqueConstraint("tenant_id", "client_request_id", name="uq_pharmacy_sale_return_idempotency"),
        CheckConstraint("refund_total > 0", name="ck_pharmacy_sale_return_positive"),
    )
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    sale_id = Column(Integer, ForeignKey("pharmacy_sales.id", ondelete="RESTRICT"), nullable=False, index=True)
    cash_session_id = Column(Integer, ForeignKey("pharmacy_cash_sessions.id", ondelete="RESTRICT"), nullable=True, index=True)
    return_number = Column(String(64), nullable=False)
    client_request_id = Column(String(80), nullable=False)
    refund_total = Column(Numeric(14, 2), nullable=False)
    reason = Column(Text, nullable=False)
    restocked = Column(Integer, nullable=False, default=0, server_default="0")
    refund_method = Column(String(24), nullable=False, default="cash", server_default="cash")
    processed_by_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PharmacySaleReturnLine(Base):
    __tablename__ = "pharmacy_sale_return_lines"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    return_id = Column(Integer, ForeignKey("pharmacy_sale_returns.id", ondelete="RESTRICT"), nullable=False, index=True)
    sale_line_id = Column(Integer, ForeignKey("pharmacy_sale_lines.id", ondelete="RESTRICT"), nullable=False)
    quantity = Column(Numeric(14, 3), nullable=False)
    refund_amount = Column(Numeric(14, 2), nullable=False)
