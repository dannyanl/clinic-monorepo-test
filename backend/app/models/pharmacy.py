from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func, true, false
from app.database.database import Base


class PharmacyProduct(Base):
    """Tenant-owned master catalogue entry; stock and batches are separate workflows."""
    __tablename__ = "pharmacy_products"
    __table_args__ = (
        UniqueConstraint("tenant_id", "sku", name="uq_pharmacy_product_tenant_sku"),
        UniqueConstraint("tenant_id", "barcode", name="uq_pharmacy_product_tenant_barcode"),
        CheckConstraint("retail_price >= 0 AND retail_tax_rate >= 0 AND retail_tax_rate <= 100", name="ck_pharmacy_product_retail_price"),
    )
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    sku = Column(String(64), nullable=False)
    barcode = Column(String(64))
    name = Column(String(255), nullable=False)
    generic_name = Column(String(255))
    active_ingredient = Column(String(255))
    strength = Column(String(120))
    dosage_form = Column(String(120))
    route = Column(String(80))
    presentation = Column(String(160))
    unit_of_measure = Column(String(40), nullable=False, server_default="unit")
    manufacturer = Column(String(180))
    marketing_authorization_holder = Column(String(180))
    therapeutic_class = Column(String(120))
    product_kind = Column(String(32), nullable=False, server_default="medication")
    sale_condition = Column(String(32), nullable=False, server_default="prescription")
    jurisdiction_code = Column(String(8), nullable=False, server_default="GLOBAL")
    regulatory_code = Column(String(120))
    storage_conditions = Column(Text)
    requires_prescription = Column(Boolean, nullable=False, default=True, server_default=true())
    controlled_substance = Column(Boolean, nullable=False, default=False, server_default=false())
    antibiotic = Column(Boolean, nullable=False, default=False, server_default=false())
    biologic = Column(Boolean, nullable=False, default=False, server_default=false())
    medical_device_class = Column(String(40))
    retail_price = Column(Numeric(14, 4), nullable=False, default=0, server_default="0")
    retail_currency = Column(String(3), nullable=False, default="USD", server_default="USD")
    retail_tax_rate = Column(Numeric(5, 2), nullable=False, default=0, server_default="0")
    is_active = Column(Boolean, nullable=False, default=True, server_default=true())
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
