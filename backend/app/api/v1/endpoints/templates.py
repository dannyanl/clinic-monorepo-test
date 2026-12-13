from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.database.database import get_db
from app.models import MessageTemplate, User

router = APIRouter(dependencies=[Depends(require_permission("admin", "read", "admin"))])
CHANNELS = {"email", "sms", "whatsapp"}
LOCALES = {"en", "es", "pt", "fr"}
EVENTS = {
    "appointment_confirmed", "appointment_reminder", "appointment_cancelled",
    "appointment_completed", "payment_received", "welcome", "custom",
}


class TemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    channel: str = "email"
    event: str = "custom"
    subject: str | None = Field(default=None, max_length=255)
    body: str = Field(min_length=1, max_length=12000)
    locale: str = Field(default="en", min_length=2, max_length=8)

    @field_validator("channel")
    @classmethod
    def validate_channel(cls, value):
        if value not in CHANNELS:
            raise ValueError("Unsupported message channel")
        return value

    @field_validator("event")
    @classmethod
    def validate_event(cls, value):
        if value not in EVENTS:
            raise ValueError("Unsupported message event")
        return value

    @field_validator("locale")
    @classmethod
    def validate_locale(cls, value):
        value = value.lower()
        if value not in LOCALES:
            raise ValueError("Unsupported message locale")
        return value


class TemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    channel: str | None = None
    event: str | None = None
    subject: str | None = Field(default=None, max_length=255)
    body: str | None = Field(default=None, min_length=1, max_length=12000)
    locale: str | None = Field(default=None, min_length=2, max_length=8)
    is_active: bool | None = None

    @field_validator("channel")
    @classmethod
    def validate_channel(cls, value):
        if value is not None and value not in CHANNELS:
            raise ValueError("Unsupported message channel")
        return value

    @field_validator("event")
    @classmethod
    def validate_event(cls, value):
        if value is not None and value not in EVENTS:
            raise ValueError("Unsupported message event")
        return value

    @field_validator("locale")
    @classmethod
    def validate_locale(cls, value):
        if value is None:
            return value
        value = value.lower()
        if value not in LOCALES:
            raise ValueError("Unsupported message locale")
        return value


def _serialize(row: MessageTemplate):
    return {
        "id": row.id, "name": row.name, "channel": row.channel,
        "event": row.event, "subject": row.subject, "body": row.body,
        "locale": row.locale, "is_active": row.is_active,
        "created_at": row.updated_at, "updated_at": row.updated_at,
    }


def _tenant_required(user: User) -> int:
    if not user.tenant_id:
        raise HTTPException(403, "A clinic context is required")
    return user.tenant_id


@router.get("")
def list_templates(user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    tenant_id = _tenant_required(user)
    rows = (db.query(MessageTemplate)
            .filter(MessageTemplate.tenant_id == tenant_id)
            .order_by(MessageTemplate.event, MessageTemplate.channel, MessageTemplate.locale).all())
    return [_serialize(row) for row in rows]


@router.post("", status_code=201,
             dependencies=[Depends(require_permission("admin", "write", "admin"))])
def create_template(payload: TemplateIn, user: User = Depends(get_current_active_user),
                    db: Session = Depends(get_db)):
    tenant_id = _tenant_required(user)
    row = MessageTemplate(
        tenant_id=tenant_id,
        code=f"tenant-{tenant_id}-{uuid4().hex}",
        name=payload.name.strip(), channel=payload.channel, event=payload.event,
        subject=payload.subject, body=payload.body, locale=payload.locale,
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.patch("/{template_id}",
              dependencies=[Depends(require_permission("admin", "write", "admin"))])
def update_template(template_id: int, payload: TemplateUpdate,
                    user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    tenant_id = _tenant_required(user)
    row = (db.query(MessageTemplate)
           .filter(MessageTemplate.id == template_id, MessageTemplate.tenant_id == tenant_id).first())
    if not row:
        raise HTTPException(404, "Message template not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.delete("/{template_id}", status_code=204,
               dependencies=[Depends(require_permission("admin", "delete", "admin"))])
def delete_template(template_id: int, user: User = Depends(get_current_active_user),
                    db: Session = Depends(get_db)):
    tenant_id = _tenant_required(user)
    row = (db.query(MessageTemplate)
           .filter(MessageTemplate.id == template_id, MessageTemplate.tenant_id == tenant_id).first())
    if not row:
        raise HTTPException(404, "Message template not found")
    db.delete(row)
    db.commit()
