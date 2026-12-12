from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.core.permissions import Role
from app.core.security import decode_token
from app.core.tenant_context import resolve_tenant
from app.database.database import get_db
from app.models import ClinicRole, Tenant, TenantMembership, User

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
    # Single-session: a token minted at an older token_version is stale.
    # A new login increments token_version, invalidating every previously
    # issued access token for that account.
    if int(payload.get("tv", 0)) != int(getattr(user, "token_version", 0)):
        raise cred_exc
    # Token integrity: the `tid` claim must still match the user's current tenant
    # (protects against tenant reassignments after login; superadmin tokens carry no tid)

    token_tid = payload.get("tid")
    # Tenant binding must match exactly, including None. Otherwise an old token
    # minted before tenant assignment/removal could cross tenant boundaries.
    try:
        normalized_token_tid = int(token_tid) if token_tid is not None else None
    except (TypeError, ValueError):
        raise cred_exc
    if normalized_token_tid != user.tenant_id:
        raise cred_exc
    # Block tenant users immediately when their clinic is suspended or pending deletion.
    if user.role != Role.SUPERADMIN and user.tenant_id is not None:
        tenant = db.get(Tenant, user.tenant_id)
        if not tenant or tenant.status != "active":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Clinic is not active")
    # Superadmin has no tenant and can access any context — skip isolation check.
    if user.role == Role.SUPERADMIN:
        request.state.tenant_id = None
        return user
    # JWT remains bound to the home tenant; secondary context requires membership.
    if _tenant and user.tenant_id != _tenant.id:
        membership = db.query(TenantMembership.id).filter(
            TenantMembership.user_id == user.id,
            TenantMembership.tenant_id == _tenant.id,
            TenantMembership.role == user.role,
            TenantMembership.status == "active",
        ).first()
        if not membership:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No active membership in selected clinic")
        request.state.tenant_id = _tenant.id
    else:
        request.state.tenant_id = user.tenant_id
    return user


def get_current_active_user(user: User = Depends(get_current_user)) -> User:
    if not user.is_active or user.deleted_at is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Inactive user")
    if getattr(user, "is_blocked", False):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Blocked user")
    return user


def require_roles(*roles: str):
    """
    Role guard dependency.  Superadmin always passes — they own the whole
    platform and are implicitly authorised for every endpoint.
    """
    def _checker(user: User = Depends(get_current_active_user)) -> User:
        if user.role == Role.SUPERADMIN:
            return user
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return user
    return _checker


# ── Granular permission checking (tenant-defined ClinicRole) ────────────────
_ACTION_TO_FIELD = {
    "read": "can_read",
    "write": "can_write",
    "delete": "can_delete",
    "export": "can_export",
}

SYSTEM_ROLE_KEYS = {"doctor", "receptionist", "nurse", "pharmacist"}


def get_role_permission_map(user: User, db: Session) -> dict[str, dict[str, bool]]:
    """Return {resource: {can_read, can_write, can_delete, can_export}} for the
    user's effective role:
      - the assigned ClinicRole (clinic_role_id), or
      - the tenant's override for the user's base role (role_key), or
      - {} when no granular role applies (legacy base-role authorisation).
    """
    role = None
    # Granular clinic roles are staff overrides only. Never let an assigned
    # clinic role elevate a patient or replace platform/clinic admin controls.
    if user.role in SYSTEM_ROLE_KEYS and user.clinic_role_id:
        role = db.get(ClinicRole, user.clinic_role_id)
        # Never honor a role assignment that points into another tenant.
        if role and role.tenant_id != user.tenant_id:
            role = None
    elif user.role in SYSTEM_ROLE_KEYS and user.tenant_id is not None:
        role = db.query(ClinicRole).filter(
            ClinicRole.tenant_id == user.tenant_id,
            ClinicRole.role_key == user.role,
            ClinicRole.is_active.is_(True),
        ).first()
    if not role or not role.is_active or not role.permissions:
        return {}
    return {
        perm.resource: {
            "can_read": perm.can_read,
            "can_write": perm.can_write,
            "can_delete": perm.can_delete,
            "can_export": perm.can_export,
        }
        for perm in role.permissions
    }


def require_permission(resource: str, action: str, *roles: str):
    """
    Granular RBAC guard.

    Rules:
      - Superadmin always passes (platform scope).
      - Users with an effective granular role (assigned ClinicRole or a
        tenant override of their base role) are authorised SOLELY by the
        granular permission on the requested resource — the base-role
        allowlist no longer restricts them.
      - Users WITHOUT a granular role keep legacy base-role authorisation.
    """
    field = _ACTION_TO_FIELD.get(action)
    if not field:
        raise ValueError(f"Unknown permission action: {action}")

    def _checker(user: User = Depends(get_current_active_user),
                 db: Session = Depends(get_db)) -> User:
        if user.role == Role.SUPERADMIN:
            return user
        perms = get_role_permission_map(user, db)
        if perms:
            if not perms.get(resource, {}).get(field, False):
                raise HTTPException(
                    status.HTTP_403_FORBIDDEN,
                    "Insufficient permissions: role lacks access to this module",
                )
            return user
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return user
    return _checker


def require_superadmin(user: User = Depends(get_current_active_user)) -> User:
    """Explicit guard for superadmin-only endpoints."""
    if user.role != Role.SUPERADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Superadmin access required")
    return user
