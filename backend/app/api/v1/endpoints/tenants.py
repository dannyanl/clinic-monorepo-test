from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, get_tenant, require_superadmin
from app.database.database import get_db
from app.models import RefreshToken, Tenant, TenantMembership, User

router = APIRouter()


class MembershipCreate(BaseModel):
    user_id: int


class MembershipOut(BaseModel):
    id: int
    tenant_id: int
    user_id: int
    role: str
    status: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)



def _invalidate_tenant_sessions(db: Session, tenant_id: int) -> None:
    user_ids = db.query(User.id).filter(User.tenant_id == tenant_id)
    db.query(User).filter(User.tenant_id == tenant_id).update(
        {User.token_version: User.token_version + 1}, synchronize_session=False
    )
    db.query(RefreshToken).filter(
        RefreshToken.user_id.in_(user_ids), RefreshToken.revoked.is_(False)
    ).update({"revoked": True}, synchronize_session=False)

SUPPORTED_LANGS = {"es", "en", "pt", "fr", "de", "it"}
SUPPORTED_CURRENCIES = {
    "USD", "EUR", "ARS", "MXN", "BRL", "CLP", "COP", "PEN",
    "UYU", "PYG", "BOB", "VES", "GBP", "CAD", "AUD", "CHF",
}


class TenantOut(BaseModel):
    id: int
    slug: str
    name: str
    plan: str
    status: str
    contact_email: str | None = None
    custom_domain: str | None = None
    timezone: str = "UTC"
    default_currency: str = "USD"
    default_lang: str = "en"
    branding_logo_url: str | None = None
    branding_primary_color: str | None = None
    branding_support_email: str | None = None
    telemedicine_enabled: bool = True
    inventory_enabled: bool = True
    insurance_enabled: bool = True

    model_config = ConfigDict(from_attributes=True)


class TenantUpdate(BaseModel):
    name: str | None = None
    plan: str | None = None
    status: str | None = None
    contact_email: EmailStr | None = None
    custom_domain: str | None = None
    timezone: str | None = None
    default_currency: str | None = None
    default_lang: str | None = None
    branding_logo_url: str | None = None
    branding_primary_color: str | None = None
    branding_support_email: str | None = None
    telemedicine_enabled: bool | None = None
    inventory_enabled: bool | None = None
    insurance_enabled: bool | None = None


class TenantCreate(BaseModel):
    slug: str
    name: str
    plan: str = "starter"
    contact_email: EmailStr | None = None
    timezone: str = "UTC"
    default_currency: str = "USD"
    default_lang: str = "en"


@router.get("/memberships", response_model=list[MembershipOut])
def list_memberships(db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    if me.role != "admin" or not me.tenant_id:
        raise HTTPException(403, "Clinic administrator required")
    return db.query(TenantMembership).filter(
        TenantMembership.tenant_id == me.tenant_id
    ).order_by(TenantMembership.created_at.desc()).all()


@router.post("/memberships", response_model=MembershipOut, status_code=201)
def create_membership(payload: MembershipCreate, db: Session = Depends(get_db),
                      me: User = Depends(get_current_active_user)):
    if me.role != "admin" or not me.tenant_id:
        raise HTTPException(403, "Clinic administrator required")
    clinic = db.get(Tenant, me.tenant_id)
    staff = db.get(User, payload.user_id)
    if not clinic or clinic.status != "active":
        raise HTTPException(403, "Clinic is not active")
    if not staff or not staff.is_active or staff.deleted_at is not None:
        raise HTTPException(404, "Active staff identity not found")
    if staff.role not in {"doctor", "receptionist", "nurse", "pharmacist"}:
        raise HTTPException(400, "Only clinical staff identities can be added")
    if staff.tenant_id == me.tenant_id:
        raise HTTPException(409, "User already belongs to this clinic")
    membership = db.query(TenantMembership).filter(
        TenantMembership.tenant_id == me.tenant_id,
        TenantMembership.user_id == staff.id,
    ).first()
    if membership and membership.status == "active":
        raise HTTPException(409, "Membership already active")
    if membership:
        membership.role = staff.role
        membership.status = "active"
        membership.revoked_at = None
        membership.created_by_id = me.id
    else:
        membership = TenantMembership(
            tenant_id=me.tenant_id, user_id=staff.id, role=staff.role,
            status="active", created_by_id=me.id,
        )
        db.add(membership)
    db.commit()
    db.refresh(membership)
    return membership


@router.delete("/memberships/{membership_id}", status_code=204)
def revoke_membership(membership_id: int, db: Session = Depends(get_db),
                      me: User = Depends(get_current_active_user)):
    if me.role != "admin" or not me.tenant_id:
        raise HTTPException(403, "Clinic administrator required")
    membership = db.query(TenantMembership).filter(
        TenantMembership.id == membership_id,
        TenantMembership.tenant_id == me.tenant_id,
    ).first()
    if not membership:
        raise HTTPException(404, "Membership not found")
    if membership.status == "active":
        membership.status = "revoked"
        membership.revoked_at = datetime.now(timezone.utc)
        db.commit()


@router.get("/current", response_model=TenantOut)
def current(t=Depends(get_tenant)):
    """Returns the tenant for the current request context (any authenticated user)."""
    if not t:
        raise HTTPException(404, "Tenant not resolved")
    return t


@router.get("", response_model=list[TenantOut],
            dependencies=[Depends(require_superadmin)])
def list_tenants(db: Session = Depends(get_db)):
    """List all tenants — superadmin only."""
    return db.query(Tenant).all()


@router.post("", response_model=TenantOut, status_code=201,
             dependencies=[Depends(require_superadmin)])
def create_tenant(payload: TenantCreate, db: Session = Depends(get_db)):
    """Create a new tenant — superadmin only."""
    if payload.default_lang not in SUPPORTED_LANGS:
        raise HTTPException(400, f"Unsupported language. Choose one of: {sorted(SUPPORTED_LANGS)}")
    if payload.default_currency not in SUPPORTED_CURRENCIES:
        raise HTTPException(400, f"Unsupported currency. Choose one of: {sorted(SUPPORTED_CURRENCIES)}")
    existing = db.query(Tenant).filter(Tenant.slug == payload.slug).first()
    if existing:
        raise HTTPException(409, "Slug already in use")
    t = Tenant(**payload.model_dump())
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


@router.patch("/{tid}", response_model=TenantOut,
              dependencies=[Depends(require_superadmin)])
def update_tenant(tid: int, payload: TenantUpdate, db: Session = Depends(get_db)):
    """Update any tenant — superadmin only."""
    t = db.get(Tenant, tid)
    if not t:
        raise HTTPException(404, "Not found")
    if t.status == "deletion_pending":
        raise HTTPException(409, "Clinic is pending deletion; restore it before editing")
    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in {"active", "suspended"}:
        raise HTTPException(400, "Status must be active or suspended; use the dedicated deletion workflow")
    if "status" in data and data["status"] != t.status:
        _invalidate_tenant_sessions(db, t.id)
    if "default_lang" in data and data["default_lang"] not in SUPPORTED_LANGS:
        raise HTTPException(400, f"Unsupported language. Choose one of: {sorted(SUPPORTED_LANGS)}")
    if "default_currency" in data and data["default_currency"] not in SUPPORTED_CURRENCIES:
        raise HTTPException(400, f"Unsupported currency. Choose one of: {sorted(SUPPORTED_CURRENCIES)}")
    for k, v in data.items():
        setattr(t, k, v)
    db.commit()
    db.refresh(t)
    return t
