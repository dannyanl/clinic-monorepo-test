from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, Numeric, String, func

from app.database.database import Base


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    sku = Column(String(64), nullable=False)
    name = Column(String(255), nullable=False)
    unit = Column(String(32), nullable=False, default="unit")
    location_id = Column(Integer, ForeignKey("locations.id"))
    stock = Column(Integer, nullable=False, default=0)
    min_stock = Column(Integer, nullable=False, default=0)
    cost = Column(Numeric(10, 2), nullable=False, default=0)
    expires_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    # Medication classification
    medication_type = Column(String(32), nullable=False, default="supply")
    is_active = Column(Boolean, nullable=False, default=True, server_default="true")
    # 'otc' = over-the-counter, 'prescription' = requires doctor Rx, 'supply' = general supply


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"

    id = Column(Integer, primary_key=True)
    item_id = Column(Integer, ForeignKey("inventory_items.id", ondelete="CASCADE"), nullable=False)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    delta = Column(Integer, nullable=False)  # +/-
    reason = Column(String(255))
    movement_type = Column(String(32), nullable=False, default="manual")
    # 'manual', 'prescription_dispensed', 'purchase', 'adjustment', 'expiry'
    prescription_id = Column(Integer, ForeignKey("prescriptions.id", ondelete="SET NULL"))
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
