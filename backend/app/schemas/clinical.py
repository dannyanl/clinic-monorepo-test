from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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
    history_present_illness: str | None = None
    medical_history: str | None = None
    surgical_history: str | None = None
    family_history: str | None = None
    medication_history: str | None = None
    physical_exam: str | None = None
    patient_instructions: str | None = None
    follow_up_plan: str | None = None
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
    history_present_illness: str | None
    medical_history: str | None
    surgical_history: str | None
    family_history: str | None
    medication_history: str | None
    physical_exam: str | None
    patient_instructions: str | None
    follow_up_plan: str | None
    closed_at: datetime | None
    closed_by_id: int | None
    follow_up_at: datetime | None
    created_at: datetime
    updated_at: datetime



class ClinicalConsultationUpdate(BaseModel):
    chief_complaint: str | None = Field(default=None, max_length=5000)
    clinical_summary: str | None = Field(default=None, max_length=10000)
    history_present_illness: str | None = Field(default=None, max_length=10000)
    medical_history: str | None = Field(default=None, max_length=10000)
    surgical_history: str | None = Field(default=None, max_length=10000)
    family_history: str | None = Field(default=None, max_length=10000)
    medication_history: str | None = Field(default=None, max_length=10000)
    physical_exam: str | None = Field(default=None, max_length=10000)
    assessment: str | None = Field(default=None, max_length=10000)
    treatment_plan: str | None = Field(default=None, max_length=10000)
    patient_instructions: str | None = Field(default=None, max_length=10000)
    follow_up_plan: str | None = Field(default=None, max_length=5000)
    follow_up_at: datetime | None = None


class ClinicalVitalCreate(BaseModel):
    systolic_bp: int | None = Field(default=None, ge=30, le=300)
    diastolic_bp: int | None = Field(default=None, ge=20, le=200)
    heart_rate: int | None = Field(default=None, ge=20, le=250)
    respiratory_rate: int | None = Field(default=None, ge=4, le=80)
    temperature_c: float | None = Field(default=None, ge=25, le=45)
    oxygen_saturation: float | None = Field(default=None, ge=50, le=100)
    weight_kg: float | None = Field(default=None, gt=0, le=500)
    height_cm: float | None = Field(default=None, gt=20, le=250)
    pain_score: int | None = Field(default=None, ge=0, le=10)
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def require_one_measurement(self):
        if not any(getattr(self, key) is not None for key in (
            "systolic_bp", "diastolic_bp", "heart_rate", "respiratory_rate",
            "temperature_c", "oxygen_saturation", "weight_kg", "height_cm", "pain_score",
        )):
            raise ValueError("At least one vital measurement is required")
        if (self.systolic_bp is None) != (self.diastolic_bp is None):
            raise ValueError("Systolic and diastolic blood pressure must be supplied together")
        return self
