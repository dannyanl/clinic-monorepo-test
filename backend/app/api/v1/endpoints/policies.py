from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.database.database import get_db
from app.models import ReminderPolicy, User

router = APIRouter(dependencies=[Depends(require_permission("admin", "read", "admin"))])
ALLOWED_CHANNELS = {"email", "sms", "whatsapp"}


class PolicyIn(BaseModel):
    name: str = Field(default="default", min_length=1, max_length=120)
    hours_before: int = Field(default=24, ge=1, le=720)
    channel: str | None = None
    channels: list[str] | None = None
    enabled: bool = True

    @field_validator("channel")
    @classmethod
    def validate_channel(cls, value):
        if value is not None and value not in ALLOWED_CHANNELS:
            raise ValueError("Unsupported reminder channel")
        return value

    @field_validator("channels")
    @classmethod
    def validate_channels(cls, values):
        if values is not None and (not values or any(v not in ALLOWED_CHANNELS for v in values)):
            raise ValueError("Unsupported reminder channel")
        return values


def _serialize(row: ReminderPolicy):
    channels = [c for c in row.channels.split(",") if c]
    return {
        "id": row.id, "name": row.name, "hours_before": row.hours_before,
        "channels": channels, "channel": channels[0] if len(channels) == 1 else None,
        "enabled": row.enabled, "is_active": row.enabled, "created_at": row.created_at,
    }


@router.get("/reminders")
def list_policies(user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    if not user.tenant_id:
        return []
    rows = (db.query(ReminderPolicy)
            .filter(ReminderPolicy.tenant_id == user.tenant_id)
            .order_by(ReminderPolicy.hours_before.asc(), ReminderPolicy.id.asc()).all())
    return [_serialize(row) for row in rows]


@router.post("/reminders", status_code=201,
             dependencies=[Depends(require_permission("admin", "write", "admin"))])
def create_policy(payload: PolicyIn, user: User = Depends(get_current_active_user),
                  db: Session = Depends(get_db)):
    if not user.tenant_id:
        raise HTTPException(403, "A clinic context is required")
    channels = payload.channels or ([payload.channel] if payload.channel else ["email"])
    channels = list(dict.fromkeys(channels))
    obj = ReminderPolicy(tenant_id=user.tenant_id, name=payload.name.strip(),
                         hours_before=payload.hours_before, channels=",".join(channels),
                         enabled=payload.enabled)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return _serialize(obj)


@router.delete("/reminders/{pid}", status_code=204,
               dependencies=[Depends(require_permission("admin", "delete", "admin"))])
def delete_policy(pid: int, user: User = Depends(get_current_active_user),
                  db: Session = Depends(get_db)):
    if not user.tenant_id:
        raise HTTPException(403, "A clinic context is required")
    policy = (db.query(ReminderPolicy)
              .filter(ReminderPolicy.id == pid, ReminderPolicy.tenant_id == user.tenant_id).first())
    if not policy:
        raise HTTPException(404, "Reminder policy not found")
    db.delete(policy)
    db.commit()
