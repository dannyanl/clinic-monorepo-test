from datetime import datetime
from pydantic import BaseModel, Field, field_validator


class EmergencyVisitCreate(BaseModel):
    encounter_id: int = Field(ge=1)
    triage_system: str = Field(min_length=2, max_length=80)
    acuity: int = Field(ge=1, le=5)
    chief_complaint: str = Field(min_length=3, max_length=10000)
    triage_notes: str | None = Field(default=None, max_length=10000)
    arrival_at: datetime | None = None


class EmergencyTriageUpdate(BaseModel):
    triage_system: str = Field(min_length=2, max_length=80)
    acuity: int = Field(ge=1, le=5)
    triage_notes: str = Field(min_length=2, max_length=10000)
    occurred_at: datetime | None = None


class EmergencyStart(BaseModel):
    assigned_doctor_id: int | None = Field(default=None, ge=1)


class EmergencyEventCreate(BaseModel):
    event_type: str
    description: str = Field(min_length=2, max_length=10000)
    occurred_at: datetime | None = None

    @field_validator("event_type")
    @classmethod
    def valid_type(cls, value):
        if value not in {"treatment", "observation", "handoff"}:
            raise ValueError("Unsupported emergency event type")
        return value


class EmergencyDisposition(BaseModel):
    disposition: str
    disposition_notes: str = Field(min_length=3, max_length=12000)
    closed_at: datetime | None = None

    @field_validator("disposition")
    @classmethod
    def valid_disposition(cls, value):
        if value not in {"home", "admitted", "surgery", "transferred", "left_without_being_seen"}:
            raise ValueError("Unsupported emergency disposition")
        return value
