"""Patient global identity and patient-controlled clinic memberships.

Clinic membership exposes the patient's basic identity only. It does not grant
cross-tenant access to clinical records; those remain isolated until an explicit
and separately audited exchange is implemented in the next block.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user
from app.core.audit import log_activity
from app.core.permissions import Role
from app.core.security import verify_password
from app.database.database import get_db
from app.models import Patient, PatientClinicMembership, RefreshToken, Tenant, User

router = APIRouter()


class LinkClinicRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)


class PatientClinicOut(BaseModel):
    tenant_id: int
    tenant_slug: str
    tenant_name: str
    network_id: int | None = None
    status: str
    source: str
    is_primary: bool
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


def _patient_for_user(db: Session, user: User) -> Patient:
    if user.role != Role.PATIENT:
        raise HTTPException(403, "Patient account required")
    patient = db.query(Patient).filter(
        Patient.user_id == user.id,
        Patient.deleted_at.is_(None),
    ).first()
    if not patient:
        raise HTTPException(404, "Patient identity not found")
    return patient


@router.get("/me/clinics", response_model=list[PatientClinicOut])
def list_my_clinics(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    patient = _patient_for_user(db, me)
    active_id = getattr(me, "active_tenant_id", None) or me.tenant_id
    rows = db.query(PatientClinicMembership, Tenant).join(
        Tenant, Tenant.id == PatientClinicMembership.tenant_id
    ).filter(
        PatientClinicMembership.patient_id == patient.id,
        PatientClinicMembership.status == "active",
        Tenant.status == "active",
    ).order_by(
        PatientClinicMembership.is_primary.desc(),
        Tenant.name.asc(),
    ).all()
    return [
        PatientClinicOut(
            tenant_id=tenant.id,
            tenant_slug=tenant.slug,
            tenant_name=tenant.name,
            network_id=tenant.network_id,
            status=membership.status,
            source=membership.source,
            is_primary=membership.is_primary,
            is_active=tenant.id == active_id,
        )
        for membership, tenant in rows
    ]


@router.post("/me/clinics/{tenant_id}", response_model=PatientClinicOut, status_code=201)
def link_clinic(
    tenant_id: int,
    payload: LinkClinicRequest,
    request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    patient = _patient_for_user(db, me)
    if not verify_password(payload.current_password, me.hashed_password):
        raise HTTPException(401, "Password confirmation failed")

    target = db.query(Tenant).filter(
        Tenant.id == tenant_id,
        Tenant.status == "active",
    ).first()
    if not target:
        raise HTTPException(404, "Clinic not found")

    membership = db.query(PatientClinicMembership).filter(
        PatientClinicMembership.patient_id == patient.id,
        PatientClinicMembership.tenant_id == target.id,
    ).with_for_update().first()
    if membership and membership.status == "active":
        raise HTTPException(409, "Patient is already linked to this clinic")

    now = datetime.now(timezone.utc)
    make_primary = patient.tenant_id is None
    if make_primary:
        # A previously unassigned account adopts the selected clinic as its
        # demographic home; activation remains a separate explicit step.
        patient.tenant_id = target.id

    # Linking one clinic in a network means linking the patient's basic
    # demographic identity to every active clinic in that same network.
    network_query = db.query(Tenant).filter(Tenant.status == "active")
    if target.network_id is not None:
        network_query = network_query.filter(Tenant.network_id == target.network_id)
    else:
        network_query = network_query.filter(Tenant.id == target.id)
    network_tenants = network_query.all()
    memberships_by_tenant = {
        row.tenant_id: row
        for row in db.query(PatientClinicMembership).filter(
            PatientClinicMembership.patient_id == patient.id,
            PatientClinicMembership.tenant_id.in_([item.id for item in network_tenants]),
        ).with_for_update().all()
    }
    for clinic in network_tenants:
        clinic_membership = memberships_by_tenant.get(clinic.id)
        is_selected_clinic = clinic.id == target.id
        source = "home" if clinic.id == patient.tenant_id else ("patient_opt_in" if is_selected_clinic else "network")
        if clinic_membership:
            clinic_membership.status = "active"
            clinic_membership.source = source
            clinic_membership.consented_at = now
            clinic_membership.revoked_at = None
            if is_selected_clinic and make_primary:
                clinic_membership.is_primary = True
        else:
            clinic_membership = PatientClinicMembership(
                patient_id=patient.id,
                tenant_id=clinic.id,
                status="active",
                source=source,
                is_primary=(is_selected_clinic and make_primary),
                consented_at=now,
            )
            db.add(clinic_membership)
        if is_selected_clinic:
            membership = clinic_membership

    log_activity(
        db, user_id=me.id, action="patient.clinic_linked",
        entity="patient_clinic_membership", entity_id=patient.id,
        metadata={"tenant_id": target.id, "network_tenant_ids": [clinic.id for clinic in network_tenants], "source": "patient_opt_in"},
        request=request,
    )
    db.commit()
    return PatientClinicOut(
        tenant_id=target.id,
        tenant_slug=target.slug,
        tenant_name=target.name,
        network_id=target.network_id,
        status="active",
        source="patient_opt_in",
        is_primary=membership.is_primary,
        is_active=target.id == (getattr(me, "active_tenant_id", None) or me.tenant_id),
    )


@router.post("/me/clinics/{tenant_id}/activate")
def activate_clinic(
    tenant_id: int,
    request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    patient = _patient_for_user(db, me)
    target = db.query(Tenant).filter(
        Tenant.id == tenant_id,
        Tenant.status == "active",
    ).first()
    if not target:
        raise HTTPException(404, "Clinic not found")
    membership = db.query(PatientClinicMembership.id).filter(
        PatientClinicMembership.patient_id == patient.id,
        PatientClinicMembership.tenant_id == target.id,
        PatientClinicMembership.status == "active",
    ).first()
    if not membership:
        raise HTTPException(403, "Patient has no active membership in this clinic")

    locked_user = db.query(User).filter(User.id == me.id).with_for_update().one()
    locked_user.active_tenant_id = target.id
    locked_user.token_version = (locked_user.token_version or 0) + 1
    db.query(RefreshToken).filter(
        RefreshToken.user_id == locked_user.id,
        RefreshToken.revoked.is_(False),
    ).update({"revoked": True}, synchronize_session=False)
    log_activity(
        db, user_id=me.id, action="patient.active_clinic_changed",
        entity="patient_clinic_membership", entity_id=patient.id,
        metadata={"tenant_id": target.id}, request=request,
    )
    db.commit()
    db.refresh(locked_user)

    # The new access token carries the selected clinic context. The refresh
    # token rotation remains bound to the same global patient account.
    from app.api.v1.endpoints.auth import _issue_tokens
    tokens = _issue_tokens(db, locked_user, request, token_version=locked_user.token_version)
    return {
        **tokens.model_dump(),
        "active_tenant_id": target.id,
        "active_tenant_name": target.name,
        "active_tenant_slug": target.slug,
    }
