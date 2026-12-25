from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr, field_validator
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, get_tenant, require_superadmin
from app.database.database import get_db
from app.models import Location, RefreshToken, Tenant, TenantMembership, User

router = APIRouter()
MEMBERSHIP_ROLES = {"doctor", "receptionist", "nurse", "pharmacist"}


class MembershipCreate(BaseModel):
    user_id: int
    role: str | None = None

    @field_validator("role")
    @classmethod
    def validate_role(cls, value):
        if value is not None and value not in MEMBERSHIP_ROLES:
            raise ValueError("Unsupported clinic staff role")
        return value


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
SUPPORTED_CURRENCIES = {"USD", "EUR", "ARS", "MXN", "BRL", "CLP", "COP", "PEN", "UYU", "PYG", "BOB", "VES", "GBP", "CAD", "AUD", "CHF"}


class TenantOut(BaseModel):
    id: int
    slug: str
    name: str
    plan: str
    status: str
    onboarding_completed: bool = True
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


class MembershipInvitationOut(BaseModel):
    id: int
    tenant_id: int
    tenant_slug: str
    tenant_name: str
    role: str
    created_at: datetime


@router.get("/memberships/invitations", response_model=list[MembershipInvitationOut])
def list_my_pending_invitations(db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    """An invited professional can discover pending invitations without PHI access."""
    rows = db.query(TenantMembership, Tenant).join(
        Tenant, Tenant.id == TenantMembership.tenant_id
    ).filter(
        TenantMembership.user_id == me.id,
        TenantMembership.status == "pending",
        Tenant.status == "active",
    ).order_by(TenantMembership.created_at.desc()).all()
    return [
        MembershipInvitationOut(
            id=membership.id,
            tenant_id=tenant.id,
            tenant_slug=tenant.slug,
            tenant_name=tenant.name,
            role=membership.role,
            created_at=membership.created_at,
        )
        for membership, tenant in rows
    ]


@router.get("/memberships", response_model=list[MembershipOut])
def list_memberships(db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    if me.role != "admin" or not me.tenant_id:
        raise HTTPException(403, "Clinic administrator required")
    return db.query(TenantMembership).filter(TenantMembership.tenant_id == me.tenant_id).order_by(TenantMembership.created_at.desc()).all()


@router.post("/memberships", response_model=MembershipOut, status_code=201)
def create_membership(payload: MembershipCreate, db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    if me.role != "admin" or not me.tenant_id:
        raise HTTPException(403, "Clinic administrator required")
    clinic = db.get(Tenant, me.tenant_id)
    staff = db.get(User, payload.user_id)
    if not clinic or clinic.status != "active":
        raise HTTPException(403, "Clinic is not active")
    if not staff or not staff.is_active or staff.deleted_at is not None:
        raise HTTPException(404, "Active staff identity not found")
    if staff.role not in MEMBERSHIP_ROLES:
        raise HTTPException(400, "Only clinical staff identities can be invited")
    if staff.tenant_id == me.tenant_id:
        raise HTTPException(409, "User already belongs to this clinic")
    role = payload.role or staff.role
    membership = db.query(TenantMembership).filter(TenantMembership.tenant_id == me.tenant_id, TenantMembership.user_id == staff.id).first()
    if membership and membership.status in {"pending", "active"}:
        raise HTTPException(409, "Invitation or membership already exists")
    if membership:
        membership.role, membership.status, membership.revoked_at, membership.created_by_id = role, "pending", None, me.id
    else:
        membership = TenantMembership(tenant_id=me.tenant_id, user_id=staff.id, role=role, status="pending", created_by_id=me.id)
        db.add(membership)
    db.commit()
    db.refresh(membership)
    return membership


@router.post("/memberships/{membership_id}/accept", response_model=MembershipOut)
def accept_membership(membership_id: int, db: Session = Depends(get_db), me: User = Depends(get_current_active_user), tenant: Tenant | None = Depends(get_tenant)):
    if not tenant or tenant.status != "active":
        raise HTTPException(404, "Invitation clinic not found")
    membership = db.query(TenantMembership).filter(
        TenantMembership.id == membership_id,
        TenantMembership.tenant_id == tenant.id,
        TenantMembership.user_id == me.id,
        TenantMembership.status == "pending",
    ).with_for_update().first()
    if not membership:
        raise HTTPException(404, "Pending invitation not found")
    membership.status = "active"
    db.commit()
    db.refresh(membership)
    return membership


@router.delete("/memberships/{membership_id}", status_code=204)
def revoke_membership(membership_id: int, db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    if not me.tenant_id:
        raise HTTPException(403, "Clinic administrator required")
    membership = db.query(TenantMembership).filter(TenantMembership.id == membership_id, TenantMembership.tenant_id == me.tenant_id).first()
    if not membership:
        raise HTTPException(404, "Membership not found")
    if me.role != "admin" and membership.user_id != me.id:
        raise HTTPException(403, "Clinic administrator required")
    if membership.status in {"active", "pending"}:
        membership.status = "revoked"
        membership.revoked_at = datetime.now(timezone.utc)
        db.commit()


class TenantOnboardingUpdate(BaseModel):
    name: str
    timezone: str = "UTC"
    default_currency: str = "USD"
    default_lang: str = "en"
    address_line: str | None = None
    city: str | None = None
    country: str | None = None
    phone: str | None = None


class TenantOnboardingOut(BaseModel):
    tenant_id: int
    slug: str
    name: str
    timezone: str
    default_currency: str
    default_lang: str
    address_line: str | None = None
    city: str | None = None
    country: str | None = None
    phone: str | None = None
    onboarding_completed: bool


def _onboarding_tenant(db: Session, me: User) -> Tenant:
    if me.role != "admin" or not me.tenant_id:
        raise HTTPException(403, "Clinic administrator required")
    tenant = db.get(Tenant, me.tenant_id)
    if not tenant or tenant.status != "active":
        raise HTTPException(403, "Active clinic required")
    return tenant


@router.get("/onboarding", response_model=TenantOnboardingOut)
def get_onboarding(db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    tenant = _onboarding_tenant(db, me)
    return TenantOnboardingOut(
        tenant_id=tenant.id, slug=tenant.slug, name=tenant.name,
        timezone=tenant.timezone, default_currency=tenant.default_currency,
        default_lang=tenant.default_lang, address_line=tenant.address_line,
        city=tenant.city, country=tenant.country, phone=tenant.phone,
        onboarding_completed=tenant.onboarding_completed,
    )


@router.put("/onboarding", response_model=TenantOnboardingOut)
def complete_onboarding(
    payload: TenantOnboardingUpdate,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant = _onboarding_tenant(db, me)
    # Serialize concurrent onboarding submissions so only one primary location
    # can be created when two requests arrive before either transaction commits.
    tenant = db.query(Tenant).filter(Tenant.id == tenant.id).with_for_update().one()
    name = payload.name.strip()
    if len(name) < 2 or len(name) > 160:
        raise HTTPException(422, "Clinic name must contain between 2 and 160 characters")
    try:
        ZoneInfo(payload.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, "Unsupported timezone")
    if payload.default_currency.upper() not in SUPPORTED_CURRENCIES:
        raise HTTPException(422, "Unsupported currency")
    if payload.default_lang.lower() not in SUPPORTED_LANGS:
        raise HTTPException(422, "Unsupported language")

    tenant.name = name
    tenant.timezone = payload.timezone
    tenant.default_currency = payload.default_currency.upper()
    tenant.default_lang = payload.default_lang.lower()
    tenant.address_line = payload.address_line
    tenant.city = payload.city
    tenant.country = payload.country
    tenant.phone = payload.phone
    if db.query(Location).filter(Location.tenant_id == tenant.id).count() == 0:
        db.add(Location(
            tenant_id=tenant.id,
            name=f"{name[:100]} - Main",
            address=payload.address_line[:255] if payload.address_line else None,
            timezone=payload.timezone,
            phone=payload.phone,
        ))
    tenant.onboarding_completed = True
    db.commit()
    db.refresh(tenant)
    return TenantOnboardingOut(
        tenant_id=tenant.id, slug=tenant.slug, name=tenant.name,
        timezone=tenant.timezone, default_currency=tenant.default_currency,
        default_lang=tenant.default_lang, address_line=tenant.address_line,
        city=tenant.city, country=tenant.country, phone=tenant.phone,
        onboarding_completed=tenant.onboarding_completed,
    )


@router.get("/current", response_model=TenantOut)
def current(t=Depends(get_tenant)):
    if not t:
        raise HTTPException(404, "Tenant not resolved")
    return t


@router.get("", response_model=list[TenantOut], dependencies=[Depends(require_superadmin)])
def list_tenants(db: Session = Depends(get_db)):
    return db.query(Tenant).all()


@router.post("", response_model=TenantOut, status_code=201, dependencies=[Depends(require_superadmin)])
def create_tenant(payload: TenantCreate, db: Session = Depends(get_db)):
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


@router.patch("/{tid}", response_model=TenantOut, dependencies=[Depends(require_superadmin)])
def update_tenant(tid: int, payload: TenantUpdate, db: Session = Depends(get_db)):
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
    for key, value in data.items():
        setattr(t, key, value)
    db.commit()
    db.refresh(t)
    return t
