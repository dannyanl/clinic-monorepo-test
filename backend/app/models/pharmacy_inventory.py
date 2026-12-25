"""Batch-controlled pharmacy inventory and procurement entities."""
from sqlalchemy import CheckConstraint, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from app.database.database import Base

class PharmacyWarehouse(Base):
    __tablename__ = "pharmacy_warehouses"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_pharmacy_warehouse_tenant_code"),)
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    code = Column(String(40), nullable=False)
    name = Column(String(160), nullable=False)
    location = Column(String(255))
    is_active = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

class PharmacySupplier(Base):
    __tablename__ = "pharmacy_suppliers"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_pharmacy_supplier_tenant_code"),)
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    code = Column(String(40), nullable=False)
    name = Column(String(180), nullable=False)
    tax_id = Column(String(80))
    contact_name = Column(String(120))
    email = Column(String(255))
    phone = Column(String(80))
    address = Column(Text)
    is_active = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

class PharmacyBatch(Base):
    __tablename__ = "pharmacy_batches"
    __table_args__ = (
        UniqueConstraint("tenant_id", "warehouse_id", "product_id", "batch_number", name="uq_pharmacy_batch_identity"),
        CheckConstraint("quantity >= 0", name="ck_pharmacy_batch_nonnegative"),
        CheckConstraint("unit_cost >= 0", name="ck_pharmacy_batch_cost_nonnegative"),
    )
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("pharmacy_products.id", ondelete="RESTRICT"), nullable=False, index=True)
    warehouse_id = Column(Integer, ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False, index=True)
    batch_number = Column(String(100), nullable=False)
    manufactured_on = Column(Date)
    expires_on = Column(Date, nullable=False, index=True)
    quantity = Column(Numeric(14, 3), nullable=False, default=0, server_default="0")
    unit_cost = Column(Numeric(14, 4), nullable=False, default=0, server_default="0")
    supplier_id = Column(Integer, ForeignKey("pharmacy_suppliers.id", ondelete="SET NULL"))
    received_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

class PharmacyStockMovement(Base):
    __tablename__ = "pharmacy_stock_movements"
    __table_args__ = (CheckConstraint("quantity_delta != 0", name="ck_pharmacy_movement_nonzero"),)
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("pharmacy_products.id", ondelete="RESTRICT"), nullable=False, index=True)
    batch_id = Column(Integer, ForeignKey("pharmacy_batches.id", ondelete="RESTRICT"), nullable=False, index=True)
    warehouse_id = Column(Integer, ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False, index=True)
    quantity_delta = Column(Numeric(14, 3), nullable=False)
    movement_type = Column(String(32), nullable=False)
    reference_type = Column(String(32))
    reference_id = Column(Integer)
    reason = Column(String(255))
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

class PharmacyPurchaseOrder(Base):
    __tablename__ = "pharmacy_purchase_orders"
    __table_args__ = (UniqueConstraint("tenant_id", "order_number", name="uq_pharmacy_po_tenant_number"),)
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    supplier_id = Column(Integer, ForeignKey("pharmacy_suppliers.id", ondelete="RESTRICT"), nullable=False)
    warehouse_id = Column(Integer, ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False)
    order_number = Column(String(60), nullable=False)
    status = Column(String(24), nullable=False, default="draft", server_default="draft")
    notes = Column(Text)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    received_at = Column(DateTime(timezone=True))

class PharmacyPurchaseOrderLine(Base):
    __tablename__ = "pharmacy_purchase_order_lines"
    __table_args__ = (
        CheckConstraint("ordered_quantity > 0", name="ck_pharmacy_po_line_ordered_positive"),
        CheckConstraint("received_quantity >= 0 AND received_quantity <= ordered_quantity", name="ck_pharmacy_po_line_received_range"),
        CheckConstraint("unit_cost >= 0", name="ck_pharmacy_po_line_cost_nonnegative"),
    )
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    purchase_order_id = Column(Integer, ForeignKey("pharmacy_purchase_orders.id", ondelete="RESTRICT"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("pharmacy_products.id", ondelete="RESTRICT"), nullable=False)
    ordered_quantity = Column(Numeric(14, 3), nullable=False)
    received_quantity = Column(Numeric(14, 3), nullable=False, default=0, server_default="0")
    unit_cost = Column(Numeric(14, 4), nullable=False)

class PharmacyTransfer(Base):
    __tablename__ = "pharmacy_transfers"
    __table_args__ = (UniqueConstraint("tenant_id", "transfer_number", name="uq_pharmacy_transfer_tenant_number"),)
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    transfer_number = Column(String(60), nullable=False)
    source_warehouse_id = Column(Integer, ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False)
    destination_warehouse_id = Column(Integer, ForeignKey("pharmacy_warehouses.id", ondelete="RESTRICT"), nullable=False)
    status = Column(String(24), nullable=False, default="draft", server_default="draft")
    notes = Column(Text)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    completed_at = Column(DateTime(timezone=True))

class PharmacyTransferLine(Base):
    __tablename__ = "pharmacy_transfer_lines"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_pharmacy_transfer_line_positive"),)
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    transfer_id = Column(Integer, ForeignKey("pharmacy_transfers.id", ondelete="RESTRICT"), nullable=False, index=True)
    batch_id = Column(Integer, ForeignKey("pharmacy_batches.id", ondelete="RESTRICT"), nullable=False)
    quantity = Column(Numeric(14, 3), nullable=False)
