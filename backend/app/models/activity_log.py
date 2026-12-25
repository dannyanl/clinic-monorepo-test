from sqlalchemy import Column, DateTime, Integer, String, Text, event, func

from app.database.database import Base


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True)
    # Keep the actor identifier as historical metadata, not a foreign key.
    user_id = Column(Integer, index=True)
    action = Column(String(120), nullable=False)
    entity = Column(String(80))
    entity_id = Column(Integer)
    metadata_json = Column(Text)
    ip = Column(String(64))
    user_agent = Column(String(255))
    created_at = Column(DateTime, server_default=func.now(), nullable=False)


@event.listens_for(ActivityLog, "before_update")
def _reject_activity_log_update(mapper, connection, target) -> None:
    raise ValueError("Activity audit logs are immutable")


@event.listens_for(ActivityLog, "before_delete")
def _reject_activity_log_delete(mapper, connection, target) -> None:
    raise ValueError("Activity audit logs are immutable")
