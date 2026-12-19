from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class AppointmentCreate(BaseModel):
    doctor_id: int
    patient_id: int | None = None
    starts_at: datetime
    appointment_type: str = "consultation"
    reason: str | None = None
    patient_notes: str | None = None
    is_telemedicine: bool = False
    location_id: int | None = None
    clinic_service_id: int | None = Field(default=None, ge=1)


class AppointmentUpdate(BaseModel):
    starts_at: datetime | None = None
    status: str | None = None
    reason: str | None = None
    notes: str | None = None
    appointment_type: str | None = None
    is_telemedicine: bool | None = None


class AppointmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    doctor_id: int
    patient_id: int
    location_id: int | None = None
    starts_at: datetime
    ends_at: datetime
    status: str
    reason: str | None = None
    notes: str | None = None
    appointment_type: str = "consultation"
    duration_minutes: int = 30
    is_telemedicine: bool = False
    telemedicine_url: str | None = None
    clinic_service_id: int | None = None
    clinic_service_name_snapshot: str | None = None
    clinic_service_duration_snapshot: int | None = None
    clinic_service_price_snapshot: Decimal | None = None
    clinic_service_currency_snapshot: str | None = None
    doctor_name: str | None = None
    patient_name: str | None = None


class AppointmentSlot(BaseModel):
    starts_at: datetime
    ends_at: datetime
    available: bool = True


class AppointmentSeriesCreate(BaseModel):
    doctor_id: int
    patient_id: int | None = None
    starts_at: datetime
    occurrences: int = Field(ge=2, le=52)
    recurrence: Literal["weekly", "biweekly", "monthly"] = "weekly"
    appointment_type: str = "consultation"
    reason: str | None = None
    is_telemedicine: bool = False


class WaitingListCreate(BaseModel):
    doctor_id: int | None = None
    specialty_id: int | None = None
    desired_from: date | None = None
    desired_to: date | None = None
    notes: str | None = None


class WaitingListOut(WaitingListCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    patient_id: int
    status: str
    created_at: datetime
