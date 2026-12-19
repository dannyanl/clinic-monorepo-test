from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.phi_audit import log_phi
from app.core.tenant_guard import block_superadmin_phi
from app.database.database import get_db
from app.models import InsuranceProvider, Patient, PatientInsurance, User
from app.schemas import (
    InsuranceProviderCreate,
    InsuranceProviderOut,
    PatientInsuranceCreate,
    PatientInsuranceOut,
)

router = APIRouter()


@router.get("/providers", response_model=list[InsuranceProviderOut])
def list_providers(db: Session = Depends(get_db)):
    return db.query(InsuranceProvider).order_by(InsuranceProvider.name).all()


@router.post(
    "/providers",
    response_model=InsuranceProviderOut,
    status_code=201,
    dependencies=[Depends(require_permission("insurance", "write", "admin"))],
)
def create_provider(payload: InsuranceProviderCreate, db: Session = Depends(get_db)):
    if db.query(InsuranceProvider).filter(InsuranceProvider.name == payload.name).first():
        raise HTTPException(409, "Provider exists")
    obj = InsuranceProvider(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def _own_patient(user: User, db: Session) -> Patient:
    block_superadmin_phi(user)
    patient = db.query(Patient).filter(
        Patient.user_id == user.id,
        Patient.tenant_id == user.tenant_id,
        Patient.deleted_at.is_(None),
    ).first()
    if not patient:
        raise HTTPException(404, "Patient profile missing")
    return patient


@router.get("/me", response_model=list[PatientInsuranceOut])
def my_insurances(
    request: Request,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    patient = _own_patient(user, db)
    rows = db.query(PatientInsurance).filter(
        PatientInsurance.patient_id == patient.id
    ).all()
    log_phi(
        db, user_id=user.id, patient_id=patient.id, action="view",
        resource="patient_insurance", tenant_id=patient.tenant_id,
        request=request,
    )
    return rows


@router.post("/me", response_model=PatientInsuranceOut, status_code=201)
def add_my_insurance(
    payload: PatientInsuranceCreate,
    request: Request,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    patient = _own_patient(user, db)
    obj = PatientInsurance(patient_id=patient.id, **payload.model_dump())
    db.add(obj)
    db.flush()
    log_phi(
        db, user_id=user.id, patient_id=patient.id, action="create",
        resource="patient_insurance", resource_id=obj.id,
        tenant_id=patient.tenant_id, request=request,
    )
    db.refresh(obj)
    return obj


@router.delete("/me/{ins_id}", status_code=204)
def delete_my_insurance(
    ins_id: int,
    request: Request,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    patient = _own_patient(user, db)
    obj = db.query(PatientInsurance).filter(
        PatientInsurance.id == ins_id,
        PatientInsurance.patient_id == patient.id,
    ).first()
    if not obj:
        raise HTTPException(404, "Not found")
    db.delete(obj)
    log_phi(
        db, user_id=user.id, patient_id=patient.id, action="delete",
        resource="patient_insurance", resource_id=ins_id,
        tenant_id=patient.tenant_id, request=request,
    )
