from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.config.settings import settings
from app.core.phi_audit import log_phi
from app.core.tenant_guard import assert_own_tenant, block_superadmin_phi
from app.database.database import get_db
from app.models import Doctor, MedicalRecord, Patient, User
from app.services import signed_links
from app.services.pdf_service import prescription_pdf

router = APIRouter()


@router.get("/{record_id}/pdf")
def record_pdf(record_id: int, request: Request, db: Session = Depends(get_db),
               user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)

    rec = db.query(MedicalRecord).options(
        joinedload(MedicalRecord.patient).joinedload(Patient.user),
        joinedload(MedicalRecord.doctor).joinedload(Doctor.user),
        joinedload(MedicalRecord.prescriptions),
    ).get(record_id)
    if not rec:
        raise HTTPException(404, "Not found")

    if user.role == "patient":
        require_permission("medical_records", "read", "patient")(user, db)
        own = db.query(Patient).filter(
            Patient.user_id == user.id,
            Patient.id == rec.patient_id,
            Patient.tenant_id == user.tenant_id,
            Patient.deleted_at.is_(None),
            Patient.user.has(User.deleted_at.is_(None) & (User.tenant_id == Patient.tenant_id)),
        ).first()
        if not own:
            raise HTTPException(404, "Medical record not found")
        p = own
    else:
        # Staff must be in the same clinic as the patient
        require_permission("medical_records", "read", "admin", "doctor", "receptionist")(user, db)
        p = db.query(Patient).filter(
            Patient.id == rec.patient_id, Patient.deleted_at.is_(None)
        ).first()
        if not p:
            raise HTTPException(404, "Patient not found")
        assert_own_tenant(user, p.tenant_id, db)
        if user.role == "doctor":
            doctor = db.query(Doctor).filter(
                Doctor.user_id == user.id,
                Doctor.tenant_id == p.tenant_id,
            ).first()
            if not doctor or doctor.id != rec.doctor_id:
                raise HTTPException(404, "Medical record not found")
    if not rec.doctor or rec.doctor.tenant_id != p.tenant_id:
        raise HTTPException(404, "Medical record not found")

    token = signed_links.make({"record_id": rec.id}, salt="rx.verify")
    verify_url = f"{settings.PUBLIC_FRONTEND_URL}/verify-prescription?token={token}"
    pdf = prescription_pdf(
        clinic_name=settings.BRAND_NAME,
        doctor_name=rec.doctor.user.full_name,
        license_no=rec.doctor.license_number,
        patient_name=rec.patient.user.full_name,
        patient_dni=rec.patient.dni,
        prescriptions=[
            {"drug": p.drug, "dosage": p.dosage, "frequency": p.frequency,
             "duration": p.duration, "instructions": p.instructions}
            for p in rec.prescriptions
        ],
        verify_url=verify_url,
    )
    log_phi(
        db, user_id=user.id, patient_id=rec.patient_id, action="export",
        resource="prescription_pdf", resource_id=rec.id,
        tenant_id=p.tenant_id, request=request,
    )
    return Response(
        pdf, media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="receta-{record_id}.pdf"',
            "Cache-Control": "no-store",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )
