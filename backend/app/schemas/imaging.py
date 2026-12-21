from datetime import datetime
from pydantic import BaseModel, Field, field_validator, model_validator


class ImagingModalityCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class ImagingStudyCreate(BaseModel):
    encounter_id: int = Field(ge=1)
    modality_id: int = Field(ge=1)
    study_name: str = Field(min_length=2, max_length=255)
    body_site: str = Field(min_length=2, max_length=120)
    laterality: str | None = None
    priority: str = "routine"
    instructions: str | None = Field(default=None, max_length=5000)
    estimated_duration_minutes: int = Field(default=30, ge=5, le=720)

    @field_validator("priority")
    @classmethod
    def valid_priority(cls, value):
        if value not in {"routine", "urgent", "stat"}:
            raise ValueError("Unsupported imaging priority")
        return value

    @field_validator("laterality")
    @classmethod
    def valid_laterality(cls, value):
        if value is not None and value not in {"left", "right", "bilateral", "not_applicable"}:
            raise ValueError("Unsupported laterality")
        return value


class ImagingSchedule(BaseModel):
    scheduled_at: datetime
    room: str = Field(min_length=1, max_length=120)


class ImagingPerformed(BaseModel):
    performed_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=5000)


class ImagingReportCreate(BaseModel):
    findings: str = Field(min_length=2, max_length=20000)
    impression: str = Field(min_length=2, max_length=10000)
    recommendations: str | None = Field(default=None, max_length=10000)


class ImagingReportAmendment(ImagingReportCreate):
    amendment_reason: str = Field(min_length=5, max_length=3000)
