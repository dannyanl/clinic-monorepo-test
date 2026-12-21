from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator

ENCOUNTER_TYPES = {"consultation", "surgery", "emergency", "inpatient", "outpatient", "telemedicine", "procedure", "laboratory", "imaging", "follow_up"}
ORDER_TYPES = {"laboratory", "imaging", "medication", "procedure", "referral", "other"}
URGENCIES = {"routine", "urgent", "stat"}


class ClinicalDiagnosisCreate(BaseModel):
    code_system: str = Field(min_length=2, max_length=16)
    code: str = Field(min_length=1, max_length=32)
    display: str = Field(min_length=1, max_length=255)
    is_primary: bool = False


class ClinicalOrderCreate(BaseModel):
    order_type: str
    description: str = Field(min_length=1, max_length=255)
    priority: str = "routine"
    code: str | None = Field(default=None, max_length=64)
    instructions: str | None = None
    due_at: datetime | None = None

    @field_validator("order_type")
    @classmethod
    def valid_order_type(cls, value):
        if value not in ORDER_TYPES:
            raise ValueError("Unsupported clinical order type")
        return value

    @field_validator("priority")
    @classmethod
    def valid_priority(cls, value):
        if value not in URGENCIES:
            raise ValueError("Unsupported order priority")
        return value


class ClinicalProcedureCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    code: str | None = Field(default=None, max_length=64)
    order_index: int | None = Field(default=None, ge=0)
    scheduled_at: datetime | None = None
    notes: str | None = None


class ClinicalReferralCreate(BaseModel):
    reason: str = Field(min_length=1)
    specialty_id: int | None = Field(default=None, ge=1)
    referred_to: str | None = Field(default=None, max_length=255)
    urgency: str = "routine"

    @field_validator("urgency")
    @classmethod
    def valid_urgency(cls, value):
        if value not in URGENCIES:
            raise ValueError("Unsupported referral urgency")
        return value


class ClinicalEncounterCreate(BaseModel):
    patient_id: int = Field(ge=1)
    doctor_id: int | None = Field(default=None, ge=1)
    appointment_id: int | None = Field(default=None, ge=1)
    location_id: int | None = Field(default=None, ge=1)
    encounter_type: str = "consultation"
    status: str = "draft"
    started_at: datetime | None = None
    chief_complaint: str | None = None
    clinical_summary: str | None = None
    assessment: str | None = None
    treatment_plan: str | None = None
    follow_up_at: datetime | None = None
    diagnoses: list[ClinicalDiagnosisCreate] = Field(default_factory=list, max_length=30)
    orders: list[ClinicalOrderCreate] = Field(default_factory=list, max_length=50)
    procedures: list[ClinicalProcedureCreate] = Field(default_factory=list, max_length=30)
    referrals: list[ClinicalReferralCreate] = Field(default_factory=list, max_length=20)

    @field_validator("encounter_type")
    @classmethod
    def valid_encounter_type(cls, value):
        if value not in ENCOUNTER_TYPES:
            raise ValueError("Unsupported encounter type")
        return value

    @field_validator("status")
    @classmethod
    def valid_status(cls, value):
        if value not in {"draft", "in_progress"}:
            raise ValueError("New encounters must start as draft or in_progress")
        return value


class ClinicalEncounterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tenant_id: int
    patient_id: int
    doctor_id: int
    appointment_id: int | None
    location_id: int | None
    encounter_type: str
    status: str
    started_at: datetime | None
    ended_at: datetime | None
    chief_complaint: str | None
    clinical_summary: str | None
    assessment: str | None
    treatment_plan: str | None
    follow_up_at: datetime | None
    created_at: datetime
    updated_at: datetime
