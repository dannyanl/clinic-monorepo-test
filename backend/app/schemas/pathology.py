from pydantic import BaseModel, Field, field_validator, model_validator


class PathologyCaseCreate(BaseModel):
    encounter_id: int = Field(ge=1)
    accession_number: str = Field(min_length=3, max_length=80)
    case_type: str
    priority: str = "routine"
    clinical_history: str | None = Field(default=None, max_length=10000)
    lab_specimen_id: int | None = Field(default=None, ge=1)
    specimens: list["PathologySpecimenCreate"] = Field(min_length=1, max_length=30)

    @field_validator("accession_number")
    @classmethod
    def accession_nonblank(cls, value):
        value = value.strip().upper()
        if not value:
            raise ValueError("Accession number cannot be blank")
        return value

    @field_validator("case_type")
    @classmethod
    def valid_case_type(cls, value):
        if value not in {"biopsy", "cytology", "histology", "surgical_pathology", "other"}:
            raise ValueError("Unsupported pathology case type")
        return value

    @field_validator("priority")
    @classmethod
    def valid_priority(cls, value):
        if value not in {"routine", "urgent", "stat"}:
            raise ValueError("Unsupported pathology priority")
        return value


class PathologySpecimenCreate(BaseModel):
    barcode: str = Field(min_length=3, max_length=80)
    site: str = Field(min_length=2, max_length=160)
    container_label: str | None = Field(default=None, max_length=160)
    fixative: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=3000)

    @field_validator("barcode", "site")
    @classmethod
    def nonblank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Specimen field cannot be blank")
        return value


class PathologyTransition(BaseModel):
    status: str
    description: str | None = Field(default=None, max_length=3000)

    @field_validator("status")
    @classmethod
    def valid_status(cls, value):
        if value not in {"grossing", "processing", "slides_ready", "diagnosis_pending"}:
            raise ValueError("Unsupported pathology transition")
        return value


class PathologyReportCreate(BaseModel):
    macroscopic_description: str | None = Field(default=None, max_length=20000)
    microscopic_description: str = Field(min_length=2, max_length=30000)
    diagnosis: str = Field(min_length=2, max_length=20000)
    comment: str | None = Field(default=None, max_length=10000)

    @field_validator("microscopic_description", "diagnosis")
    @classmethod
    def report_nonblank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Report field cannot be blank")
        return value


class PathologyReportAmendment(PathologyReportCreate):
    amendment_reason: str = Field(min_length=5, max_length=3000)

    @field_validator("amendment_reason")
    @classmethod
    def reason_nonblank(cls, value):
        value = value.strip()
        if len(value) < 5:
            raise ValueError("Amendment reason is too short")
        return value
