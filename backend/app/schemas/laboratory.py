from datetime import datetime
from pydantic import BaseModel, Field, field_validator, model_validator


class LabTestCreate(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=2, max_length=255)
    specimen_type: str = Field(min_length=2, max_length=80)
    unit: str | None = Field(default=None, max_length=40)
    reference_range: str | None = Field(default=None, max_length=255)


class LabOrderCreate(BaseModel):
    encounter_id: int = Field(ge=1)
    test_id: int = Field(ge=1)
    priority: str = "routine"
    instructions: str | None = Field(default=None, max_length=5000)

    @field_validator("priority")
    @classmethod
    def valid_priority(cls, value):
        if value not in {"routine", "urgent", "stat"}:
            raise ValueError("Unsupported laboratory priority")
        return value


class LabSpecimenCollect(BaseModel):
    barcode: str = Field(min_length=3, max_length=80)
    collected_at: datetime | None = None


class LabSpecimenReceive(BaseModel):
    received_at: datetime | None = None
    rejected: bool = False
    rejection_reason: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def require_rejection_reason(self):
        if self.rejected and not (self.rejection_reason or "").strip():
            raise ValueError("A rejection reason is required")
        return self


class LabResultCreate(BaseModel):
    value_text: str | None = Field(default=None, max_length=10000)
    numeric_value: float | None = Field(default=None, allow_inf_nan=False)
    unit: str | None = Field(default=None, max_length=40)
    reference_range: str | None = Field(default=None, max_length=255)
    abnormal_flag: str | None = None
    critical_flag: bool = False
    interpretation: str | None = Field(default=None, max_length=5000)

    @field_validator("abnormal_flag")
    @classmethod
    def valid_abnormal_flag(cls, value):
        if value is not None and value not in {"low", "high", "abnormal"}:
            raise ValueError("Unsupported abnormal flag")
        return value

    @model_validator(mode="after")
    def require_result_value(self):
        if self.value_text is None and self.numeric_value is None:
            raise ValueError("A text or numeric result is required")
        if self.value_text is not None and not self.value_text.strip():
            raise ValueError("Text result cannot be blank")
        return self


class LabResultAmendment(LabResultCreate):
    amendment_reason: str = Field(min_length=5, max_length=3000)


class LabOrderCancel(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)
