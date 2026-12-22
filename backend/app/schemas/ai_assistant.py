from pydantic import BaseModel, Field, field_validator


class AIDraftRequest(BaseModel):
    task: str
    source_text: str = Field(min_length=20, max_length=20000)
    instructions: str | None = Field(default=None, max_length=2000)
    encounter_id: int | None = Field(default=None, ge=1)
    no_phi_confirmed: bool = False

    @field_validator("task")
    @classmethod
    def valid_task(cls, value):
        if value not in {"clinical_summary", "administrative_summary", "workflow_suggestions"}:
            raise ValueError("Unsupported AI task")
        return value

    @field_validator("source_text")
    @classmethod
    def nonblank_source(cls, value):
        value = value.strip()
        if len(value) < 20:
            raise ValueError("Source text must contain at least 20 characters")
        return value

    @field_validator("instructions")
    @classmethod
    def clean_instructions(cls, value):
        return value.strip() if value else None
