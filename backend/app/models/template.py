from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, func

from app.database.database import Base


class MessageTemplate(Base):
    __tablename__ = "message_templates"

    id = Column(Integer, primary_key=True)
    # Legacy platform templates retain a null tenant and are not exposed for clinic editing.
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True, index=True)
    code = Column(String(64), unique=True, nullable=False)
    name = Column(String(120), nullable=False, default="Custom message")
    event = Column(String(64), nullable=False, default="custom")
    channel = Column(String(16), nullable=False, default="email")
    subject = Column(String(255))
    body = Column(Text, nullable=False)
    locale = Column(String(8), nullable=False, default="es")
    is_active = Column(Boolean, nullable=False, default=True)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
