"""Tenant-defined roles: custom roles + base-role permission overrides."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.core.permissions import Role
from app.database.database import get_db
from app.models import ClinicRole, RolePermission, User

router = APIRouter()

RESOURCES = [
    "patients", "doctors", "appointments", "medical_records",
    "inventory", "pharmacy_catalog", "pharmacy_inventory", "pharmacy_prescriptions", "pharmacy_dispensing", "pharmacy_pos", "laboratory", "imaging", "pathology", "reports", "payments", "insurance", "admin", "users",
]

EDITABLE_BASE_KEYS = {"doctor", "receptionist", "nurse", "pharmacist"}
BASE_ROLE_LABELS = {
    "doctor": "Médico / Doctor",
    "receptionist": "Recepcionista",
    "nurse": "Enfermero/a",
    "pharmacist": "Farmacéutico/a",
}


class PermissionIn(BaseModel):
    resource: str
    can_read: bool = False
    can_write: bool = False
    can_delete: bool = False
    can_export: bool = False


class PermissionOut(BaseModel):
    id: int
    resource: str
    can_read: bool
    can_write: bool
    can_delete: bool
    can_export: bool

    model_config = ConfigDict(from_attributes=True)


class ClinicRoleIn(BaseModel):
    name: str
    description: str | None = None
    role_key: str | None = None
    permissions: list[PermissionIn] = []


class ClinicRoleOut(BaseModel):
    id: int
    tenant_id: int
    name: str
    description: str | None = None
    is_active: bool
    role_key: str | None = None
    permissions: list[PermissionOut] = []

    model_config = ConfigDict(from_attributes=True)


def _replace_permissions(db: Session, role: ClinicRole, perms: list[PermissionIn]) -> None:
    if not perms:
        raise HTTPException(400, "A role needs at least one permission")
    db.query(RolePermission).filter(RolePermission.role_id == role.id).delete()
    for p in perms:
        if p.resource not in RESOURCES:
            raise HTTPException(400, f"Unknown resource: {p.resource}")
        db.add(RolePermission(role_id=role.id, **p.model_dump()))


@router.get("", response_model=list[ClinicRoleOut],
           dependencies=[Depends(require_permission("admin", "read", Role.ADMIN))])
def list_roles(db: Session = Depends(get_db),
               user: User = Depends(get_current_active_user)):
    return (
        db.query(ClinicRole)
        .filter(ClinicRole.tenant_id == user.tenant_id, ClinicRole.is_active.is_(True))
        .order_by(ClinicRole.role_key.is_(None), ClinicRole.name)
        .all()
    )


@router.post("", response_model=ClinicRoleOut, status_code=201,
            dependencies=[Depends(require_permission("admin", "write", Role.ADMIN))])
def create_role(payload: ClinicRoleIn, request: Request,
                db: Session = Depends(get_db),
                user: User = Depends(get_current_active_user)):
    if payload.role_key:
        if payload.role_key not in EDITABLE_BASE_KEYS:
            raise HTTPException(400, "Only doctor, receptionist, nurse and pharmacist can be customised")
        # Upsert into the tenant's existing override row (revert = reactivate).
        existing = db.query(ClinicRole).filter(
            ClinicRole.tenant_id == user.tenant_id,
            ClinicRole.role_key == payload.role_key,
        ).first()
        if existing:
            existing.is_active = True
            existing.description = payload.description
            _replace_permissions(db, existing, payload.permissions)
            db.commit()
            db.refresh(existing)
            log_activity(db, user_id=user.id, action="clinic_role.update",
                         entity="clinic_role", entity_id=existing.id, request=request)
            return existing
        role = ClinicRole(
            tenant_id=user.tenant_id,
            name=BASE_ROLE_LABELS[payload.role_key],
            description=payload.description,
            role_key=payload.role_key,
        )
    else:
        role = ClinicRole(
            tenant_id=user.tenant_id,
            name=payload.name,
            description=payload.description,
        )
    db.add(role)
    db.flush()
    _replace_permissions(db, role, payload.permissions)
    db.commit()
    db.refresh(role)
    log_activity(db, user_id=user.id, action="clinic_role.create",
                 entity="clinic_role", entity_id=role.id, request=request)
    return role


@router.patch("/{role_id}", response_model=ClinicRoleOut,
            dependencies=[Depends(require_permission("admin", "write", Role.ADMIN))])
def update_role(role_id: int, payload: ClinicRoleIn, request: Request,
                db: Session = Depends(get_db),
                user: User = Depends(get_current_active_user)):
    role = db.query(ClinicRole).filter(
        ClinicRole.id == role_id, ClinicRole.tenant_id == user.tenant_id
    ).first()
    if not role:
        raise HTTPException(404, "Role not found")
    if role.role_key:
        # Base-role overrides: name is locked to the system label.
        role.description = payload.description
    else:
        role.name = payload.name
        role.description = payload.description
    _replace_permissions(db, role, payload.permissions)
    db.commit()
    db.refresh(role)
    log_activity(db, user_id=user.id, action="clinic_role.update",
                 entity="clinic_role", entity_id=role.id, request=request)
    return role


@router.delete("/{role_id}", status_code=204,
            dependencies=[Depends(require_permission("admin", "delete", Role.ADMIN))])
def delete_role(role_id: int, request: Request,
                db: Session = Depends(get_db),
                user: User = Depends(get_current_active_user)):
    role = db.query(ClinicRole).filter(
        ClinicRole.id == role_id, ClinicRole.tenant_id == user.tenant_id
    ).first()
    if not role:
        raise HTTPException(404, "Role not found")
    role.is_active = False
    db.commit()
    log_activity(db, user_id=user.id, action="clinic_role.delete",
                 entity="clinic_role", entity_id=role.id, request=request)

