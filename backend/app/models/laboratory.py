from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func
from app.database.database import Base


class LabTest(Base):
    __tablename__ = "lab_tests"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    code = Column(String(64), nullable=False)
    name = Column(String(255), nullable=False)
    specimen_type = Column(String(80), nullable=False)
    unit = Column(String(40))
    reference_range = Column(String(255))
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_lab_test_tenant_code"),)


class LabOrder(Base):
    __tablename__ = "lab_orders"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    encounter_id = Column(Integer, ForeignKey("clinical_encounters.id", ondelete="RESTRICT"), nullable=False, index=True)
    clinical_order_id = Column(Integer, ForeignKey("clinical_orders.id", ondelete="SET NULL"), unique=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True)
    test_id = Column(Integer, ForeignKey("lab_tests.id", ondelete="RESTRICT"), nullable=False)
    priority = Column(String(16), nullable=False, default="routine")
    status = Column(String(24), nullable=False, default="requested")
    instructions = Column(Text)
    requested_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (
        CheckConstraint("priority IN ('routine','urgent','stat')", name="ck_lab_order_priority"),
        CheckConstraint("status IN ('requested','collection_pending','collected','received','processing','result_pending','completed','cancelled','rejected')", name="ck_lab_order_status"),
        Index("ix_lab_orders_tenant_status_priority", "tenant_id", "status", "priority", "created_at"),
        Index("ix_lab_orders_tenant_encounter", "tenant_id", "encounter_id"),
    )


class LabSpecimen(Base):
    __tablename__ = "lab_specimens"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("lab_orders.id", ondelete="RESTRICT"), nullable=False, unique=True)
    barcode = Column(String(80), nullable=False)
    specimen_type = Column(String(80), nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    collected_at = Column(DateTime(timezone=True))
    collected_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    received_at = Column(DateTime(timezone=True))
    received_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    rejection_reason = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (
        UniqueConstraint("tenant_id", "barcode", name="uq_lab_specimen_tenant_barcode"),
        CheckConstraint("status IN ('pending','collected','received','rejected')", name="ck_lab_specimen_status"),
    )


class LabResult(Base):
    __tablename__ = "lab_results"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("lab_orders.id", ondelete="RESTRICT"), nullable=False, index=True)
    specimen_id = Column(Integer, ForeignKey("lab_specimens.id", ondelete="RESTRICT"), nullable=False)
    value_text = Column(Text)
    numeric_value = Column(Numeric(14, 4))
    unit = Column(String(40))
    reference_range = Column(String(255))
    abnormal_flag = Column(String(16))
    critical_flag = Column(Integer, nullable=False, default=0)
    interpretation = Column(Text)
    status = Column(String(16), nullable=False, default="draft")
    amendment_reason = Column(Text)
    amended_from_id = Column(Integer, ForeignKey("lab_results.id", ondelete="RESTRICT"))
    entered_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    verified_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    verified_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (
        CheckConstraint("abnormal_flag IS NULL OR abnormal_flag IN ('low','high','abnormal')", name="ck_lab_result_abnormal_flag"),
        CheckConstraint("critical_flag IN (0,1)", name="ck_lab_result_critical_flag"),
        CheckConstraint("status IN ('draft','verified','superseded')", name="ck_lab_result_status"),
        Index("ix_lab_results_tenant_order_created", "tenant_id", "order_id", "created_at"),
    )


class LabEvent(Base):
    __tablename__ = "lab_events"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("lab_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(64), nullable=False)
    description = Column(Text, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
