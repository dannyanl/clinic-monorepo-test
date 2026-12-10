from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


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
