from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.tenant_guard import tenant_scope_ids
from app.database.database import get_db
from app.models import ClinicRole, RefreshToken, User
from app.schemas import UserOut, UserUpdate

router = APIRouter()

_ADMIN_ROLES = (Role.ADMIN, Role.SUPERADMIN)


@router.get("/", response_model=list[UserOut],
            dependencies=[Depends(require_permission("users", "read",
                            Role.ADMIN, Role.SUPERADMIN))])
def list_users(me: User = Depends(get_current_active_user),
               db: Session = Depends(get_db)):
    if me.role == Role.SUPERADMIN:
        return db.query(User).filter(User.role != Role.PATIENT).order_by(User.created_at.desc()).all()
    ids = tenant_scope_ids(me, db)
    return (db.query(User).filter(User.tenant_id.in_(ids))
            .order_by(User.created_at.desc()).all())


@router.get("/{user_id}", response_model=UserOut,
           dependencies=[Depends(require_permission("users", "read",
                           Role.ADMIN, Role.SUPERADMIN, Role.DOCTOR, Role.RECEPTIONIST,
                           Role.PATIENT))])
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    if me.role not in _ADMIN_ROLES and me.id != user_id:
        raise HTTPException(403, "Forbidden")
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "Not found")
    if me.role == Role.SUPERADMIN and user.role == Role.PATIENT:
        raise HTTPException(404, "Not found")
    if me.role == Role.ADMIN and user.tenant_id not in tenant_scope_ids(me, db):
        raise HTTPException(403, "Forbidden")
    return user


@router.patch("/{user_id}", response_model=UserOut,
            dependencies=[Depends(require_permission("users", "write",
                            Role.ADMIN, Role.SUPERADMIN, Role.DOCTOR, Role.RECEPTIONIST,
                            Role.PATIENT))])
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "Not found")
    if me.role == Role.SUPERADMIN and user.role == Role.PATIENT:
        raise HTTPException(404, "Not found")
    if me.role not in _ADMIN_ROLES and me.id != user_id:
        raise HTTPException(403, "Forbidden")
    if me.role == Role.ADMIN and user.tenant_id not in tenant_scope_ids(me, db):
        raise HTTPException(403, "Forbidden")
    data = payload.model_dump(exclude_unset=True)
    if user.role == Role.ADMIN and (
        data.get("role") not in (None, Role.ADMIN)
        or data.get("is_active") is False
    ):
        active_admins = db.query(User).filter(
            User.tenant_id == user.tenant_id,
            User.role == Role.ADMIN,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        ).count()
        if active_admins <= 1:
            raise HTTPException(409, "Cannot disable or demote the clinic's last active administrator")
    if me.role not in _ADMIN_ROLES:
        data.pop("role", None)
        data.pop("is_active", None)
        data.pop("clinic_role_id", None)
    # Validate role changes against the system role allowlist. Tenant admins
    # may manage operational roles but cannot grant admin/platform privileges.
    if "role" in data:
        allowed_roles = {"patient", "doctor", "receptionist", "nurse", "pharmacist"}
        if me.role == Role.SUPERADMIN:
            allowed_roles = allowed_roles | {Role.ADMIN, Role.SUPERADMIN}
        if data["role"] not in allowed_roles:
            raise HTTPException(403, "You cannot assign this system role")
    # A clinic role is always bound to the target user's own clinic, not merely
    # any clinic in the acting admin's network scope.
    if "clinic_role_id" in data and data["clinic_role_id"] is not None:
        if user.role not in {"doctor", "receptionist", "nurse", "pharmacist"}:
            raise HTTPException(400, "Clinic roles can only be assigned to eligible staff")
        role = db.get(ClinicRole, data["clinic_role_id"])
        if not role or role.tenant_id != user.tenant_id or not role.is_active:
            raise HTTPException(400, "Clinic role must belong to the user's clinic")
    # A custom clinic role can change effective permissions just as a base
    # role can; invalidate existing access and refresh tokens on reassignment.
    security_changed = any(
        key in data and data[key] != getattr(user, key)
        for key in ("role", "is_active", "clinic_role_id")
    )
    for k, v in data.items():
        setattr(user, k, v)
    if security_changed:
        user.token_version = (user.token_version or 0) + 1
        db.query(RefreshToken).filter(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked.is_(False),
        ).update({"revoked": True}, synchronize_session=False)
    db.commit()
    db.refresh(user)
    return user
