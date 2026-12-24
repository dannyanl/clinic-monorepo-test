from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, text
from app.database.database import Base

class TenantNetworkAdmin(Base):
    __tablename__ = "tenant_network_admins"
    id = Column(Integer, primary_key=True)
    network_id = Column(Integer, ForeignKey("tenant_networks.id", ondelete="CASCADE"), nullable=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    is_active = Column(Boolean, nullable=False, default=True, server_default="true")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    __table_args__ = (
        CheckConstraint("(network_id IS NOT NULL AND tenant_id IS NULL) OR (network_id IS NULL AND tenant_id IS NOT NULL)", name="ck_network_admin_exact_scope"),
        UniqueConstraint("network_id", "tenant_id", "user_id", name="uq_network_admin_scope_user"),
        Index("uq_network_admin_network_user", "network_id", "user_id", unique=True, postgresql_where=text("network_id IS NOT NULL"), sqlite_where=text("network_id IS NOT NULL")),
        Index("uq_network_admin_tenant_user", "tenant_id", "user_id", unique=True, postgresql_where=text("tenant_id IS NOT NULL"), sqlite_where=text("tenant_id IS NOT NULL")),
    )

class PatientRecordTransferRequest(Base):
    __tablename__ = "patient_record_transfer_requests"
    id = Column(Integer, primary_key=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True)
    source_tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    destination_tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    source_network_id = Column(Integer, ForeignKey("tenant_networks.id", ondelete="SET NULL"))
    destination_network_id = Column(Integer, ForeignKey("tenant_networks.id", ondelete="SET NULL"))
    status = Column(String(32), nullable=False, default="submitted", server_default="submitted", index=True)
    reason = Column(Text)
    patient_consent_at = Column(DateTime(timezone=True), nullable=False)
    submitted_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    reviewed_at = Column(DateTime(timezone=True))
    reviewed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    expires_at = Column(DateTime(timezone=True), nullable=False)
    idempotency_key = Column(String(80), nullable=False)
    clarification_message = Column(Text)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    __table_args__ = (
        CheckConstraint("status IN ('submitted','under_review','needs_clarification','approved_partially','rejected','transferred','cancelled','expired','failed')", name="ck_patient_transfer_status"),
        UniqueConstraint("patient_id", "idempotency_key", name="uq_patient_transfer_idempotency"),
    )

class PatientRecordTransferItem(Base):
    __tablename__ = "patient_record_transfer_items"
    id = Column(Integer, primary_key=True)
    request_id = Column(Integer, ForeignKey("patient_record_transfer_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    resource_type = Column(String(48), nullable=False)
    source_record_id = Column(String(80), nullable=False)
    approved = Column(Boolean, nullable=False, default=False, server_default="false")
    source_checksum = Column(String(64))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    __table_args__ = (UniqueConstraint("request_id", "resource_type", "source_record_id", name="uq_transfer_request_source_item"),)

class PatientTransferredRecord(Base):
    __tablename__ = "patient_transferred_records"
    id = Column(Integer, primary_key=True)
    request_id = Column(Integer, ForeignKey("patient_record_transfer_requests.id", ondelete="RESTRICT"), nullable=False, index=True)
    transfer_item_id = Column(Integer, ForeignKey("patient_record_transfer_items.id", ondelete="RESTRICT"), nullable=False, unique=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True)
    destination_tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    source_tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False)
    source_resource_type = Column(String(48), nullable=False)
    source_record_id = Column(String(80), nullable=False)
    payload_json = Column(Text, nullable=False)
    checksum_sha256 = Column(String(64), nullable=False)
    approved_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    approved_at = Column(DateTime(timezone=True), nullable=False)
    imported_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    provenance_json = Column(Text, nullable=False)
    __table_args__ = (
        UniqueConstraint("transfer_item_id", name="uq_imported_transfer_item"),
        UniqueConstraint("destination_tenant_id", "source_tenant_id", "source_resource_type", "source_record_id", name="uq_imported_source_record_per_tenant"),
    )


class PatientTransferredAttachment(Base):
    """Private destination-owned copy of a source patient document attachment."""
    __tablename__ = "patient_transferred_attachments"
    id = Column(Integer, primary_key=True)
    transferred_record_id = Column(Integer, ForeignKey("patient_transferred_records.id", ondelete="RESTRICT"), nullable=False, unique=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True)
    source_tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False)
    destination_tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    source_document_id = Column(Integer, nullable=False)
    storage_path = Column(String(700), nullable=False)
    file_name = Column(String(255), nullable=False)
    mime_type = Column(String(128), nullable=False)
    file_size = Column(Integer, nullable=False)
    checksum_sha256 = Column(String(64), nullable=False)
    provenance_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    __table_args__ = (
        UniqueConstraint("destination_tenant_id", "source_tenant_id", "source_document_id",
                         name="uq_transferred_attachment_source_per_destination"),
        CheckConstraint("file_size > 0", name="ck_transferred_attachment_positive_size"),
    )
