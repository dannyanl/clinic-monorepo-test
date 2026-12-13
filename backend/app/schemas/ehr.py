from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class PrescriptionBase(BaseModel):
    drug: str
    dosage: str | None = None
    frequency: str | None = None
    duration: str | None = None
    instructions: str | None = None


class PrescriptionCreate(PrescriptionBase):
    pass


class PrescriptionOut(PrescriptionBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


class AttachmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    filename: str
    content_type: str | None = None
    size_bytes: int | None = None
    created_at: datetime


class MedicalRecordBase(BaseModel):
    chief_complaint: str | None = None
    diagnosis: str | None = None
    icd10_code: str | None = None
    icd11_code: str | None = None
    treatment_plan: str | None = None
    notes: str | None = None
    systolic_bp_mm_hg: int | None = Field(default=None, ge=40, le=300)
    diastolic_bp_mm_hg: int | None = Field(default=None, ge=20, le=200)
    heart_rate_bpm: int | None = Field(default=None, ge=20, le=250)
    respiratory_rate_min: int | None = Field(default=None, ge=4, le=80)
    temperature_celsius: float | None = Field(default=None, ge=25, le=45)
    oxygen_saturation_pct: float | None = Field(default=None, ge=50, le=100)
    weight_kg: float | None = Field(default=None, ge=0.2, le=500)
    height_cm: float | None = Field(default=None, ge=20, le=250)

    @model_validator(mode="after")
    def validate_blood_pressure(self):
        if (self.systolic_bp_mm_hg is not None and self.diastolic_bp_mm_hg is not None
                and self.systolic_bp_mm_hg <= self.diastolic_bp_mm_hg):
            raise ValueError("Systolic blood pressure must be greater than diastolic pressure")
        return self


class MedicalRecordCreate(MedicalRecordBase):
    patient_id: int
    appointment_id: int | None = None
    doctor_id: int | None = None   # Required for admin/receptionist; auto from doctor user profile
    prescriptions: list[PrescriptionCreate] = []


class MedicalRecordUpdate(MedicalRecordBase):
    prescriptions: list[PrescriptionCreate] | None = None


class MedicalRecordOut(MedicalRecordBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    patient_id: int
    doctor_id: int
    appointment_id: int | None = None
    created_at: datetime
    updated_at: datetime
    bmi: float | None = None
    prescriptions: list[PrescriptionOut] = []
    attachments: list[AttachmentOut] = []


# ── Medical Certificates ──────────────────────────────────────────────────────

CERTIFICATE_TYPES = {
    "work":       "Aptitud laboral",
    "sick_leave": "Licencia por enfermedad",
    "sport":      "Aptitud deportiva",
    "study":      "Aptitud escolar/universitaria",
    "travel":     "Apto para viaje",
    "disability": "Certificado de discapacidad",
    "other":      "Certificado médico general",
}


class CertificateCreate(BaseModel):
    patient_id: int
    appointment_id: int | None = None
    certificate_type: str = "work"
    purpose: str | None = None
    content: str                     # Main body text of the certificate
    valid_days: int | None = None    # e.g. 30 days
    diagnosis_hidden: bool = True    # Whether to include ICD code on the certificate


class CertificateUpdate(BaseModel):
    content: str | None = None
    purpose: str | None = None
    valid_days: int | None = None
    is_revoked: bool | None = None


class CertificateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    patient_id: int
    doctor_id: int
    appointment_id: int | None = None
    certificate_type: str
    purpose: str | None = None
    content: str
    valid_days: int | None = None
    serial_number: str
    is_revoked: bool
    issued_at: datetime
    expires_at: datetime | None = None
    doctor_name: str | None = None
    patient_name: str | None = None
    tenant_name: str | None = None


class CertificateVerifyOut(BaseModel):
    """Public-facing verification result. Deliberately excludes patient PHI."""
    found: bool
    serial_number: str
    status: str                 # "valid" | "expired" | "revoked"
    certificate_type: str | None = None
    certificate_type_label: str | None = None
    issued_at: datetime | None = None
    expires_at: datetime | None = None
    doctor_name: str | None = None
    tenant_name: str | None = None
