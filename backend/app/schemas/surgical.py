from datetime import datetime
from pydantic import BaseModel, Field, field_validator


class SurgicalCaseCreate(BaseModel):
    encounter_id: int = Field(ge=1)
    surgeon_id: int | None = Field(default=None, ge=1)
    anesthetist_id: int | None = Field(default=None, ge=1)
    location_id: int | None = Field(default=None, ge=1)
    operating_room: str = Field(min_length=1, max_length=120)
    procedure_name: str = Field(min_length=2, max_length=255)
    procedure_code: str | None = Field(default=None, max_length=64)
    diagnosis: str = Field(min_length=2, max_length=10000)
    urgency: str = "elective"
    scheduled_at: datetime
    estimated_duration_minutes: int = Field(default=60, ge=5, le=1440)

    @field_validator("urgency")
    @classmethod
    def valid_urgency(cls, value):
        if value not in {"elective", "urgent", "emergency"}:
            raise ValueError("Unsupported surgical urgency")
        return value


class SurgicalPreopUpdate(BaseModel):
    preoperative_assessment: str = Field(min_length=5, max_length=12000)
    asa_class: int = Field(ge=1, le=6)
    fasting_confirmed: bool
    allergies_reviewed: bool
    identity_site_verified: bool


class SurgicalConsentConfirmation(BaseModel):
    confirmed: bool


class SurgicalStart(BaseModel):
    anesthesia_type: str = Field(min_length=2, max_length=80)
    anesthesia_notes: str | None = Field(default=None, max_length=10000)
    planned_start_at: datetime | None = None


class SurgicalEventCreate(BaseModel):
    event_type: str = Field(min_length=2, max_length=40)
    description: str = Field(min_length=2, max_length=5000)
    occurred_at: datetime


class SurgicalMaterialCreate(BaseModel):
    item_name: str = Field(min_length=1, max_length=180)
    quantity: float = Field(gt=0, le=100000)
    unit: str = Field(default="unit", min_length=1, max_length=24)
    lot_number: str | None = Field(default=None, max_length=100)
    serial_number: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=500)


class SurgicalIntraopUpdate(BaseModel):
    incision_at: datetime | None = None
    closure_at: datetime | None = None
    operative_findings: str | None = Field(default=None, max_length=12000)
    operative_report: str = Field(min_length=5, max_length=20000)
    complications: str | None = Field(default=None, max_length=12000)


class SurgicalRecoveryCreate(BaseModel):
    consciousness: str | None = Field(default=None, max_length=80)
    airway_status: str | None = Field(default=None, max_length=80)
    pain_score: int | None = Field(default=None, ge=0, le=10)
    nausea_present: bool = False
    vital_signs_summary: str | None = Field(default=None, max_length=5000)
    recovery_notes: str = Field(min_length=2, max_length=12000)
    discharge_ready: bool = False
