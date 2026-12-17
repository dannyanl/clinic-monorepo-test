import hashlib
import json

from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String, Text, event, func
from sqlalchemy.orm import Session

from app.database.database import Base


class ConsentTemplate(Base):
    __tablename__ = "consent_templates"

    id = Column(Integer, primary_key=True)
    # NULL denotes a platform-wide legacy template; new clinic templates are tenant-bound.
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True, index=True)
    code = Column(String(64), nullable=False, unique=True)
    title = Column(String(255), nullable=False)
    body = Column(Text, nullable=False)
    version = Column(Integer, nullable=False, default=1)
    active = Column(String(8), nullable=False, default="active")


class ConsentSignature(Base):
    __tablename__ = "consent_signatures"
    __table_args__ = (
        Index(
            "uq_consent_signature_patient_template_version",
            "patient_id", "template_id", "template_version",
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True)
    template_id = Column(Integer, ForeignKey("consent_templates.id"), nullable=False)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True)
    template_version = Column(Integer, nullable=True)
    # Historical patient identifier: preserve signed evidence if a patient row is physically deleted.
    patient_id = Column(Integer, nullable=False)
    signed_at = Column(DateTime, server_default=func.now(), nullable=False)
    signature_text = Column(String(255), nullable=False)
    ip = Column(String(64))
    user_agent = Column(String(255))
    snapshot = Column(Text, nullable=False)
    snapshot_code = Column(String(64), nullable=True)
    snapshot_title = Column(String(255), nullable=True)
    snapshot_sha256 = Column(String(64), nullable=True)
    signature_sha256 = Column(String(64), nullable=True)


def consent_digest(value: dict) -> str:
    """Stable SHA-256 digest for the canonical consent payload."""
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@event.listens_for(ConsentSignature, "before_update")
def _reject_consent_signature_update(mapper, connection, target) -> None:
    raise ValueError("Consent signatures are immutable")


@event.listens_for(ConsentSignature, "before_delete")
def _reject_consent_signature_delete(mapper, connection, target) -> None:
    raise ValueError("Consent signatures are immutable")
