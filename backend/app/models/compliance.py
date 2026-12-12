from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, event, func
from sqlalchemy.orm import relationship

from app.database.database import Base


class PHIAccessLog(Base):
    __tablename__ = "phi_access_logs"

    id = Column(Integer, primary_key=True)
    # Historical identifiers intentionally have no foreign keys: audit evidence
    # must survive patient, user, and clinic deletion.
    tenant_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True)
    patient_id = Column(Integer, nullable=False, index=True)
    action = Column(String(32), nullable=False)
    resource = Column(String(64), nullable=False)
    resource_id = Column(Integer)
    purpose = Column(String(160))
    ip = Column(String(64))
    user_agent = Column(String(255))
    created_at = Column(DateTime, server_default=func.now(), nullable=False, index=True)


class PrivacyPolicy(Base):
    __tablename__ = "privacy_policies"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    kind = Column(String(32), nullable=False)
    version = Column(String(32), nullable=False)
    content = Column(Text, nullable=False)
    effective_at = Column(DateTime, server_default=func.now(), nullable=False)
    active = Column(String(8), nullable=False, default="true")

    acceptances = relationship("PolicyAcceptance", back_populates="policy", cascade="all, delete-orphan")


class PolicyAcceptance(Base):
    __tablename__ = "policy_acceptances"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    policy_id = Column(Integer, ForeignKey("privacy_policies.id", ondelete="CASCADE"), nullable=False)
    ip = Column(String(64))
    user_agent = Column(String(255))
    accepted_at = Column(DateTime, server_default=func.now(), nullable=False)

    policy = relationship("PrivacyPolicy", back_populates="acceptances")


class DataExportRequest(Base):
    __tablename__ = "data_export_requests"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"))
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(16), nullable=False)
    status = Column(String(16), nullable=False, default="pending")
    notes = Column(Text)
    download_token = Column(String(128))
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    resolved_at = Column(DateTime)


@event.listens_for(PHIAccessLog, "before_update")
def _reject_phi_log_update(mapper, connection, target) -> None:
    raise ValueError("PHI audit logs are immutable")


@event.listens_for(PHIAccessLog, "before_delete")
def _reject_phi_log_delete(mapper, connection, target) -> None:
    raise ValueError("PHI audit logs are immutable")
