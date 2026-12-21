from datetime import datetime
from pydantic import BaseModel, Field, field_validator


class ImagingModalityCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("code", "name")
    @classmethod
    def nonblank_modality_fields(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Value cannot be blank")
        return value


class ImagingStudyCreate(BaseModel):
    encounter_id: int = Field(ge=1)
    modality_id: int = Field(ge=1)
    study_name: str = Field(min_length=2, max_length=255)
    body_site: str = Field(min_length=2, max_length=120)
    laterality: str | None = None
    priority: str = "routine"
    instructions: str | None = Field(default=None, max_length=5000)
    estimated_duration_minutes: int = Field(default=30, ge=5, le=720)

    @field_validator("study_name", "body_site")
    @classmethod
    def nonblank_study_fields(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Value cannot be blank")
        return value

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

    @field_validator("room")
    @classmethod
    def nonblank_room(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Room cannot be blank")
        return value


class ImagingPerformed(BaseModel):
    performed_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=5000)


class ImagingReportCreate(BaseModel):
    findings: str = Field(min_length=2, max_length=20000)
    impression: str = Field(min_length=2, max_length=10000)
    recommendations: str | None = Field(default=None, max_length=10000)

    @field_validator("findings", "impression")
    @classmethod
    def nonblank_report_fields(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Report content cannot be blank")
        return value


class ImagingReportAmendment(ImagingReportCreate):
    amendment_reason: str = Field(min_length=5, max_length=3000)

    @field_validator("amendment_reason")
    @classmethod
    def nonblank_amendment_reason(cls, value):
        value = value.strip()
        if len(value) < 5:
            raise ValueError("Amendment reason must contain at least five characters")
        return value
