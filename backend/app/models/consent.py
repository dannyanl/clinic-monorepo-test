from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String, Text, func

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
    template_version = Column(Integer, nullable=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    signed_at = Column(DateTime, server_default=func.now(), nullable=False)
    signature_text = Column(String(255), nullable=False)
    ip = Column(String(64))
    user_agent = Column(String(255))
    snapshot = Column(Text, nullable=False)
