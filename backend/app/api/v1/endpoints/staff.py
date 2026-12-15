"""
Staff management endpoint.
Admins manage their own clinic's staff (doctors, receptionists, nurses, etc.).
All operations are strictly scoped to the admin's tenant_id.
"""
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.security import hash_password
from app.core.tenant_guard import assert_own_tenant, assert_location_tenant, block_superadmin_phi
from app.database.database import get_db
from app.models import ClinicRole, Doctor, Location, RefreshToken, Specialty, User
from app.services.saas_billing_service import assert_plan_limit

router = APIRouter()

STAFF_ROLES = {"doctor", "receptionist", "nurse", "pharmacist"}


class StaffOut(BaseModel):
    id: int
    full_name: str
    email: str
    phone: Optional[str] = None
    role: str
    clinic_role_id: Optional[int] = None
    is_active: bool
    created_at: str
    doctor_id: Optional[int] = None
    specialty: Optional[str] = None
    location_id: Optional[int] = None
    location_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class StaffCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2)
    phone: Optional[str] = None
    password: str = Field(..., min_length=8)
    role: Optional[str] = Field(None, pattern="^(doctor|receptionist|nurse|pharmacist)$")
    clinic_role_id: Optional[int] = None
    # Doctor-specific fields
    specialty_id: Optional[int] = None
    license_number: Optional[str] = None
    bio: Optional[str] = None
    consultation_fee: float = Field(default=0.0, ge=0)
    location_id: Optional[int] = None


class StaffUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    role: Optional[str] = Field(None, pattern="^(doctor|receptionist|nurse|pharmacist)$")
    clinic_role_id: Optional[int] = None
    is_active: Optional[bool] = None
    location_id: Optional[int] = None


def _to_out(u: User) -> StaffOut:
    doctor_id = None
    specialty = None
    location_id = None
    location_name = None
    if u.doctor:
        doctor_id = u.doctor.id
        if u.doctor.specialty:
            specialty = u.doctor.specialty.name
        location_id = u.doctor.location_id
        if u.doctor.location:
            location_name = u.doctor.location.name
    return StaffOut(
        id=u.id,
        full_name=u.full_name,
        email=u.email,
        phone=u.phone,
        role=u.role,
        clinic_role_id=u.clinic_role_id,
        is_active=u.is_active,
        created_at=u.created_at.isoformat() if u.created_at else "",
        doctor_id=doctor_id,
        specialty=specialty,
        location_id=location_id,
        location_name=location_name,
    )


def _validate_clinic_role(db: Session, role_id: int | None, tenant_id: int) -> None:
    """Ensure an assigned clinic role exists and belongs to the same tenant."""
    if role_id is None:
        return
    role = db.get(ClinicRole, role_id)
    if not role or role.tenant_id != tenant_id or not role.is_active:
        raise HTTPException(400, "Clinic role not found in your clinic")


@router.get("", response_model=list[StaffOut],
            dependencies=[Depends(require_permission("users", "read", Role.ADMIN))])
def list_staff(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
    q: str | None = Query(None),
    role: str | None = Query(None),
    include_inactive: bool = Query(False),
):
    """List all staff members in the admin's clinic."""
    block_superadmin_phi(me)

    query = (
        db.query(User)
        .options(
            joinedload(User.doctor).joinedload(Doctor.specialty),
            joinedload(User.doctor).joinedload(Doctor.location),
        )
        .filter(
            User.tenant_id == me.tenant_id,
            User.role.in_(STAFF_ROLES),
            User.deleted_at.is_(None),
        )
    )
    if not include_inactive:
        query = query.filter(User.is_active == True)
    if role:
        query = query.filter(User.role == role)
    if q:
        query = query.filter(User.full_name.ilike(f"%{q}%"))

    return [_to_out(u) for u in query.order_by(User.full_name).all()]


@router.post("", response_model=StaffOut, status_code=201,
             dependencies=[Depends(require_permission("users", "write", Role.ADMIN))])
def create_staff(
    payload: StaffCreateRequest,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    """Admin creates a new staff member in their clinic."""
    block_superadmin_phi(me)
    if me.role != Role.ADMIN or me.tenant_id is None:
        raise HTTPException(403, "Clinic administrator membership required")

    base_role = payload.role or "receptionist"
    assert_plan_limit(db, me.tenant_id, "staff")
    if base_role == "doctor":
        assert_plan_limit(db, me.tenant_id, "doctors")

    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(409, "Email already registered")

    _validate_clinic_role(db, payload.clinic_role_id, me.tenant_id)

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        phone=payload.phone,
        hashed_password=hash_password(payload.password),
        role=base_role,
        tenant_id=me.tenant_id,
        clinic_role_id=payload.clinic_role_id,
        is_active=True,
        email_verified=True,  # Admin-created accounts are pre-verified
    )
    db.add(user)
    db.flush()

    # If role is doctor, create Doctor profile
    if base_role == "doctor":
        assert_location_tenant(db, payload.location_id, me.tenant_id)
        if not payload.specialty_id:
            raise HTTPException(400, "specialty_id is required for doctor role")
        if not payload.license_number:
            raise HTTPException(400, "license_number is required for doctor role")
        if not db.get(Specialty, payload.specialty_id):
            raise HTTPException(400, "Specialty not found")
        doctor = Doctor(
            user_id=user.id,
            specialty_id=payload.specialty_id,
            license_number=payload.license_number,
            bio=payload.bio,
            consultation_fee=payload.consultation_fee,
            location_id=payload.location_id,
            tenant_id=me.tenant_id,
        )
        db.add(doctor)

    db.commit()
    db.refresh(user)
    # Reload with relationships
    u = db.query(User).options(
        joinedload(User.doctor).joinedload(Doctor.specialty),
    ).get(user.id)
    return _to_out(u)


@router.patch("/{user_id}", response_model=StaffOut,
              dependencies=[Depends(require_permission("users", "write", Role.ADMIN))])
def update_staff(
    user_id: int,
    payload: StaffUpdateRequest,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    """Admin updates a staff member's profile."""
    block_superadmin_phi(me)

    u = db.query(User).options(
        joinedload(User.doctor).joinedload(Doctor.specialty),
    ).get(user_id)
    if not u:
        raise HTTPException(404, "User not found")
    assert_own_tenant(me, u.tenant_id, db)
    if u.role not in STAFF_ROLES:
        raise HTTPException(400, "Cannot edit non-staff users via this endpoint")

    data = payload.model_dump(exclude_unset=True)
    if "role" in data and data["role"] not in STAFF_ROLES:
        raise HTTPException(403, "This endpoint cannot grant privileged roles")
    if "clinic_role_id" in data:
        _validate_clinic_role(db, data["clinic_role_id"], u.tenant_id)
    if "location_id" in data:
        if not u.doctor:
            raise HTTPException(400, "Only doctor profiles can be assigned to a clinic location")
        assert_location_tenant(db, data["location_id"], u.tenant_id)
        u.doctor.location_id = data.pop("location_id")
    security_changed = any(
        key in data and data[key] != getattr(u, key)
        for key in ("role", "is_active")
    )
    for k, v in data.items():
        setattr(u, k, v)
    if security_changed:
        u.token_version = (u.token_version or 0) + 1
        db.query(RefreshToken).filter(
            RefreshToken.user_id == u.id, RefreshToken.revoked.is_(False)
        ).update({"revoked": True}, synchronize_session=False)

    db.commit()
    db.refresh(u)
    return _to_out(u)


@router.post("/{user_id}/toggle", response_model=StaffOut,
             dependencies=[Depends(require_permission("users", "write", Role.ADMIN))])
def toggle_staff_active(
    user_id: int,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    """Activate or deactivate a staff member."""
    block_superadmin_phi(me)

    u = db.query(User).options(
        joinedload(User.doctor).joinedload(Doctor.specialty),
    ).get(user_id)
    if not u:
        raise HTTPException(404, "User not found")
    assert_own_tenant(me, u.tenant_id, db)
    if u.role not in STAFF_ROLES:
        raise HTTPException(400, "Cannot toggle non-staff users")
    if u.id == me.id:
        raise HTTPException(400, "Cannot deactivate yourself")

    u.is_active = not u.is_active
    u.token_version = (u.token_version or 0) + 1
    db.query(RefreshToken).filter(
        RefreshToken.user_id == u.id, RefreshToken.revoked.is_(False)
    ).update({"revoked": True}, synchronize_session=False)
    db.commit()
    db.refresh(u)
    return _to_out(u)


@router.delete("/{user_id}", status_code=204,
               dependencies=[Depends(require_permission("users", "delete", Role.ADMIN))])
def remove_staff(
    user_id: int,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    """Soft-delete a staff member from the clinic."""
    block_superadmin_phi(me)

    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    assert_own_tenant(me, u.tenant_id, db)
    if u.role not in STAFF_ROLES:
        raise HTTPException(400, "Cannot remove non-staff users via this endpoint")
    if u.id == me.id:
        raise HTTPException(400, "Cannot remove yourself")

    now = datetime.now(timezone.utc)
    u.deleted_at = now
    u.is_active = False
    u.token_version = (u.token_version or 0) + 1
    db.query(RefreshToken).filter(
        RefreshToken.user_id == u.id, RefreshToken.revoked.is_(False)
    ).update({"revoked": True}, synchronize_session=False)
    db.commit()
