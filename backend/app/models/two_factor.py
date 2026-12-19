from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, func

from app.database.database import Base


class TwoFactorSecret(Base):
    __tablename__ = "two_factor_secrets"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"),
                     unique=True, nullable=False)
    # Active secret remains usable until a pending rotation is confirmed.
    secret = Column(String(255), nullable=False)
    pending_secret = Column(String(255), nullable=True)
    enabled = Column(Boolean, nullable=False, default=False)
    backup_codes = Column(Text)
    pending_backup_codes = Column(Text, nullable=True)
    # Last accepted TOTP counter; prevents replay within the valid time window.
    last_used_step = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    confirmed_at = Column(DateTime(timezone=True))
