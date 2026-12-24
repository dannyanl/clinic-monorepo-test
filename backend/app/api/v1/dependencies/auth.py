from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy import or_
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from app.config.settings import settings
from app.core.permissions import Role
from app.core.security import decode_token
from app.core.tenant_context import resolve_tenant
from app.database.database import get_db
from app.models import ClinicRole, PatientRecordTransferRequest, Tenant, TenantMembership, TenantNetworkAdmin, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_PREFIX}/auth/login")


def get_tenant(request: Request, db: Session = Depends(get_db)) -> Optional[Tenant]:
    cached = getattr(request.state, "_tenant_cache", None)
    if cached is not None:
        return cached or None
    t = resolve_tenant(request, db)
    request.state._tenant_cache = t or False
    return t


def require_tenant(t: Optional[Tenant] = Depends(get_tenant)) -> Tenant:
    if not t:
        raise HTTPException(404, "Tenant not found")
    if t.status != "active":
        raise HTTPException(403, "Tenant is not active")
    return t


def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    _tenant: Optional[Tenant] = Depends(get_tenant),
) -> User:
    cred_exc = HTTPException(status.HTTP_401_UNAUTHORIZED, "Could not validate credentials")
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise cred_exc
        user_id = int(payload.get("sub"))
    except (JWTError, ValueError, TypeError):
        raise cred_exc
    user = db.get(User, user_id)
    if not user or not user.is_active or user.deleted_at is not None or getattr(user, "is_blocked", False):
        raise cred_exc
    if int(payload.get("tv", 0)) != int(getattr(user, "token_version", 0)):
        raise cred_exc

    token_tid = payload.get("tid")
    try:
        normalized_token_tid = int(token_tid) if token_tid is not None else None
    except (TypeError, ValueError):
        raise cred_exc
    expected_tenant_id = (
        getattr(user, "active_tenant_id", None) or user.tenant_id
        if user.role == Role.PATIENT else user.tenant_id
    )
    if normalized_token_tid != expected_tenant_id:
        raise cred_exc

    # Patient accounts have one global identity and may select only clinics
    # where an active PatientClinicMembership exists. This never grants access
    # to clinical records in another tenant; each clinical resource stays scoped.
    if user.role == Role.PATIENT:
        if expected_tenant_id is not None and _tenant is not None and _tenant.id != expected_tenant_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Selected clinic does not match the patient session")
        if expected_tenant_id is not None:
            from app.models import Patient, PatientClinicMembership
            selected_tenant = db.get(Tenant, expected_tenant_id)
            patient = db.query(Patient).filter(
                Patient.user_id == user.id, Patient.deleted_at.is_(None)
            ).first()
            membership = db.query(PatientClinicMembership).filter(
                PatientClinicMembership.patient_id == patient.id if patient else False,
                PatientClinicMembership.tenant_id == expected_tenant_id,
            ).first()
            if (not membership and patient and patient.tenant_id == expected_tenant_id
                    and selected_tenant and selected_tenant.status == "active"):
                # Compatibility for legacy/imported patient rows created before
                # membership records existed. This only restores the exact home
                # clinic link; it never grants access to another tenant.
                membership = PatientClinicMembership(
                    patient_id=patient.id,
                    tenant_id=expected_tenant_id,
                    status="active",
                    source="home",
                    is_primary=True,
                )
                db.add(membership)
                db.commit()
            if (not selected_tenant or selected_tenant.status != "active"
                    or not membership or membership.status != "active"):
                raise HTTPException(status.HTTP_403_FORBIDDEN, "No active patient membership in selected clinic")
            set_committed_value(user, "tenant_id", expected_tenant_id)
        request.state.tenant_id = expected_tenant_id
        request.state.effective_role = str(user.role)
        return user

    if user.role != Role.SUPERADMIN and user.tenant_id is not None:
        home_tenant = db.get(Tenant, user.tenant_id)
        if not home_tenant or home_tenant.status != "active":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Clinic is not active")
    if user.role == Role.SUPERADMIN:
        request.state.tenant_id = None
        request.state.effective_role = str(user.role)
        return user

    # A pending invitation is authenticated only for its own acceptance endpoint.
    is_acceptance = request.url.path.endswith("/accept") and "/tenants/memberships/" in request.url.path
    if _tenant and user.tenant_id != _tenant.id:
        membership = db.query(TenantMembership).filter(
            TenantMembership.user_id == user.id,
            TenantMembership.tenant_id == _tenant.id,
        ).first()
        if not membership or membership.status not in ({"active", "pending"} if is_acceptance else {"active"}):
            # Network administrators receive a narrowly scoped authentication
            # exception for the transfer workflow only. This must not grant
            # access to any other clinic API or clinical module.
            origin_prefix = f"{settings.API_V1_PREFIX}/patient-record-transfers/origin/"
            origin_route = request.url.path.startswith(origin_prefix)
            network_admin = None
            if origin_route:
                scope_query = db.query(TenantNetworkAdmin).filter(
                    TenantNetworkAdmin.user_id == user.id,
                    TenantNetworkAdmin.is_active.is_(True),
                )
                source_tenant = None
                suffix = request.url.path[len(origin_prefix):].split("/", 1)[0]
                if suffix != "inbox":
                    try:
                        transfer_id = int(suffix)
                    except (TypeError, ValueError):
                        transfer_id = None
                    transfer_request = db.get(PatientRecordTransferRequest, transfer_id) if transfer_id else None
                    source_tenant = db.get(Tenant, transfer_request.source_tenant_id) if transfer_request else None
                    if source_tenant and source_tenant.network_id is not None:
                        # Accept either a network-wide grant or an exact-clinic
                        # grant. A clinic grant remains limited to that clinic.
                        scope_query = scope_query.filter(or_(
                            TenantNetworkAdmin.network_id == source_tenant.network_id,
                            TenantNetworkAdmin.tenant_id == source_tenant.id,
                        ))
                    elif source_tenant:
                        scope_query = scope_query.filter(TenantNetworkAdmin.tenant_id == source_tenant.id)
                    else:
                        scope_query = scope_query.filter(TenantNetworkAdmin.id == -1)
                network_admin = scope_query.first()
            if network_admin:
                request.state.tenant_id = source_tenant.id if source_tenant else _tenant.id
                request.state.effective_role = "network_admin"
                return user
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No active membership in selected clinic")
        if membership.role not in SYSTEM_ROLE_KEYS:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid clinic membership role")
        if membership.status == "pending" and not is_acceptance:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Clinic invitation must be accepted first")
        if membership.status == "active":
            # Apply tenant-specific role only to this request's ORM identity.
            # set_committed_value avoids persisting these context values on flush.
            set_committed_value(user, "tenant_id", _tenant.id)
            set_committed_value(user, "role", membership.role)
            set_committed_value(user, "clinic_role_id", None)
            request.state.tenant_id = _tenant.id
            request.state.effective_role = membership.role
        else:
            request.state.tenant_id = _tenant.id
            request.state.effective_role = str(user.role)
    else:
        request.state.tenant_id = user.tenant_id
        request.state.effective_role = str(user.role)
    return user


def get_current_active_user(user: User = Depends(get_current_user)) -> User:
    if not user.is_active or user.deleted_at is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Inactive user")
    if getattr(user, "is_blocked", False):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Blocked user")
    return user


def require_roles(*roles: str):
    def _checker(user: User = Depends(get_current_active_user)) -> User:
        if user.role == Role.SUPERADMIN:
            return user
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return user
    return _checker


_ACTION_TO_FIELD = {"read": "can_read", "write": "can_write", "delete": "can_delete", "export": "can_export"}
SYSTEM_ROLE_KEYS = {"doctor", "receptionist", "nurse", "pharmacist"}


def get_role_permission_map(user: User, db: Session) -> dict[str, dict[str, bool]]:
    role = None
    if user.role in SYSTEM_ROLE_KEYS and user.clinic_role_id:
        assigned = db.get(ClinicRole, user.clinic_role_id)
        if not assigned or assigned.tenant_id != user.tenant_id or not assigned.is_active:
            return {}
        role = assigned
    elif user.role in SYSTEM_ROLE_KEYS and user.tenant_id is not None:
        role = db.query(ClinicRole).filter(
            ClinicRole.tenant_id == user.tenant_id,
            ClinicRole.role_key == user.role,
            ClinicRole.is_active.is_(True),
        ).first()
    if not role or not role.is_active or not role.permissions:
        return {}
    return {perm.resource: {"can_read": perm.can_read, "can_write": perm.can_write,
                            "can_delete": perm.can_delete, "can_export": perm.can_export}
            for perm in role.permissions}


def require_permission(resource: str, action: str, *roles: str):
    field = _ACTION_TO_FIELD.get(action)
    if not field:
        raise ValueError(f"Unknown permission action: {action}")
    def _checker(user: User = Depends(get_current_active_user), db: Session = Depends(get_db)) -> User:
        if user.role == Role.SUPERADMIN:
            return user
        perms = get_role_permission_map(user, db)
        if perms:
            if not perms.get(resource, {}).get(field, False):
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions: role lacks access to this module")
            return user
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return user
    return _checker


def require_superadmin(user: User = Depends(get_current_active_user)) -> User:
    if user.role != Role.SUPERADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Superadmin access required")
    return user
