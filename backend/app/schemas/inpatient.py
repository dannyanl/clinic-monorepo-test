from datetime import datetime
from pydantic import BaseModel, Field, field_validator


class InpatientUnitCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    unit_type: str = "general"
    description: str | None = Field(default=None, max_length=500)
    location_id: int | None = Field(default=None, ge=1)

    @field_validator("unit_type")
    @classmethod
    def valid_type(cls, value):
        if value not in {"general","icu","step_down","pediatric","maternity","emergency","other"}:
            raise ValueError("Unsupported inpatient unit type")
        return value


class InpatientBedCreate(BaseModel):
    bed_label: str = Field(min_length=1, max_length=40)
    bed_type: str = "standard"
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("bed_type")
    @classmethod
    def valid_type(cls, value):
        if value not in {"standard","isolation","icu","pediatric","maternity","other"}:
            raise ValueError("Unsupported bed type")
        return value


class InpatientBedStatusUpdate(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def valid_status(cls, value):
        if value not in {"available","maintenance","blocked"}:
            raise ValueError("Unsupported bed status")
        return value


class InpatientAdmissionCreate(BaseModel):
    encounter_id: int = Field(ge=1)
    bed_id: int = Field(ge=1)
    attending_doctor_id: int | None = Field(default=None, ge=1)
    admission_reason: str = Field(min_length=3, max_length=10000)
    priority: str = "routine"
    admitted_at: datetime | None = None

    @field_validator("priority")
    @classmethod
    def valid_priority(cls, value):
        if value not in {"routine","urgent","stat"}:
            raise ValueError("Unsupported admission priority")
        return value


class InpatientTransferCreate(BaseModel):
    to_bed_id: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=5000)
    transferred_at: datetime | None = None


class NursingNoteCreate(BaseModel):
    note_type: str = "progress"
    shift: str | None = Field(default=None, max_length=16)
    note: str = Field(min_length=2, max_length=10000)
    observations: str | None = Field(default=None, max_length=10000)
    pain_score: int | None = Field(default=None, ge=0, le=10)
    recorded_at: datetime | None = None

    @field_validator("shift")
    @classmethod
    def valid_shift(cls, value):
        if value is not None and value not in {"day", "evening", "night"}:
            raise ValueError("Unsupported nursing shift")
        return value

    @field_validator("note_type")
    @classmethod
    def valid_type(cls, value):
        if value not in {"admission","progress","medication","handover","incident","other"}:
            raise ValueError("Unsupported nursing note type")
        return value


class InpatientDischarge(BaseModel):
    discharge_summary: str = Field(min_length=10, max_length=20000)
    discharge_condition: str = Field(min_length=2, max_length=40)
    discharge_instructions: str = Field(min_length=5, max_length=12000)
    discharged_at: datetime | None = None
