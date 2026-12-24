from datetime import date, timedelta
from urllib.parse import quote
import re
import secrets

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user
from app.config.settings import settings
from app.core.audit import log_activity
from app.core.permissions import Role
from app.core.rate_limit import limiter
from app.core.security import (
    _aware,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_opaque_token,
    new_jti,
    new_random_token,
    now_utc,
    verify_password,
)
from app.database.database import get_db
from app.models import (
    ClinicRole,
    EmailVerificationToken,
    PasswordResetToken,
    PlatformSetting,
    Patient,
    RefreshToken,
    Tenant,
    User,
)
from app.schemas import (
    EmailVerifyConfirm,
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    Token,
    UserMeOut,
)
from app.services import totp_service
from app.services.notification_service import (
    send_email_verification,
    send_password_reset,
)

router = APIRouter()

LOCKOUT_THRESHOLD = 5
LOCKOUT_MINUTES = 15


def _ensure_public_registration_enabled(db: Session) -> None:
    setting = db.query(PlatformSetting).filter(
        PlatformSetting.key == "public_registration_enabled"
    ).first()
    if setting is not None and setting.value is False:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Public registration is currently disabled")


def _record_failed_login(db: Session, user: User) -> None:
    user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
    if user.failed_login_attempts >= LOCKOUT_THRESHOLD:
        user.locked_until = now_utc() + timedelta(minutes=LOCKOUT_MINUTES)
        user.failed_login_attempts = 0
    db.commit()


class LoginWith2FA(LoginRequest):
    totp_code: str | None = None


class PatientRegisterRequest(BaseModel):
    """Registration for patients — they choose which clinic to join."""
    email: EmailStr
    full_name: str = Field(..., min_length=2)
    phone: str | None = None
    password: str = Field(..., min_length=8)
    tenant_id: int | None = None   # chosen clinic; can be left blank and assigned later
    dni: str | None = Field(default=None, max_length=40)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    identity_country_code: str | None = Field(default=None, min_length=2, max_length=2, pattern="^[A-Za-z]{2}$")
    birth_date: date | None = None


class AdminRegisterRequest(BaseModel):
    """Public SaaS clinic-owner registration request."""
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    password: str = Field(..., min_length=8, max_length=128)
    clinic_name: str = Field(..., min_length=2, max_length=160)
    clinic_address: str | None = Field(default=None, max_length=500)
    clinic_city: str | None = Field(default=None, max_length=120)
    clinic_country: str | None = Field(default=None, max_length=80)
    clinic_phone: str | None = Field(default=None, max_length=40)
    clinic_lat: float | None = Field(default=None, ge=-90, le=90)
    clinic_lng: float | None = Field(default=None, ge=-180, le=180)
    timezone: str = Field(default="UTC", max_length=64)
    default_currency: str = Field(default="USD", min_length=3, max_length=8)
    default_lang: str = Field(default="en", min_length=2, max_length=8)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        return str(value).strip().lower()

    @field_validator("full_name", "clinic_name")
    @classmethod
    def normalize_names(cls, value):
        return value.strip()


class RegistrationAccepted(BaseModel):
    detail: str


class EmailVerificationResendRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        return str(value).strip().lower()


class StaffRegisterRequest(BaseModel):
    """Admin registers a staff member and assigns role."""
    email: EmailStr
    full_name: str = Field(..., min_length=2)
    phone: str | None = None
    password: str = Field(..., min_length=8)
    role: str = Field(..., pattern="^(doctor|receptionist|nurse|pharmacist)$")
    clinic_role_id: int | None = None   # tenant custom role


def _issue_tokens(db: Session, user: User, request: Request,
                  token_version: int | None = None) -> Token:
    tv = token_version if token_version is not None else getattr(user, "token_version", 0)
    jti = new_jti()
    refresh, expires_at = create_refresh_token(user.id, jti, token_version=tv)
    db.add(RefreshToken(
        user_id=user.id, jti=jti, expires_at=expires_at,
        user_agent=(request.headers.get("user-agent") if request else None),
        ip=(request.client.host if request and request.client else None),
    ))
    db.commit()
    token_tenant_id = (
        getattr(user, "active_tenant_id", None) or getattr(user, "tenant_id", None)
        if user.role == Role.PATIENT else getattr(user, "tenant_id", None)
    )
    selected_tenant = db.get(Tenant, token_tenant_id) if token_tenant_id is not None else None
    return Token(
        access_token=create_access_token(
            user.id, user.role, token_tenant_id,
            token_version=tv,
            tenant_slug=selected_tenant.slug if selected_tenant else None,
        ),
        refresh_token=refresh,
    )


@router.post("/register/patient", response_model=Token, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/hour")
def register_patient(request: Request, payload: PatientRegisterRequest,
                     background: BackgroundTasks, db: Session = Depends(get_db)):
    """Patient self-registration — can choose a clinic at signup."""
    _ensure_public_registration_enabled(db)
    if payload.dni and payload.identity_country_code:
        possible_duplicate = db.query(Patient).join(User).filter(
            func.lower(Patient.dni) == payload.dni.strip().lower(),
            func.upper(Patient.identity_country_code) == payload.identity_country_code.strip().upper(),
            Patient.deleted_at.is_(None),
            User.deleted_at.is_(None),
        ).first()
        if possible_duplicate:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "A patient identity with these details may already exist. Recover the existing account instead of registering again.",
            )
    if db.query(User).filter(func.lower(User.email) == payload.email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    # Validate tenant if provided
    tenant_id = None
    if payload.tenant_id:
        t = db.query(Tenant).filter(Tenant.id == payload.tenant_id, Tenant.status == "active").first()
        if not t:
            raise HTTPException(400, "Selected clinic not found or inactive")
        tenant_id = t.id
        from app.services.saas_billing_service import assert_plan_limit
        assert_plan_limit(db, tenant_id, "patients")

    user = User(
        email=payload.email, full_name=payload.full_name, phone=payload.phone,
        hashed_password=hash_password(payload.password), role="patient",
        tenant_id=tenant_id, active_tenant_id=tenant_id,
    )
    db.add(user)
    db.flush()
    patient = Patient(
        user_id=user.id, tenant_id=tenant_id, dni=payload.dni.strip() if payload.dni else None,
        country_code=payload.country_code.strip().upper() if payload.country_code else None,
        identity_country_code=payload.identity_country_code.strip().upper() if payload.identity_country_code else None,
        birth_date=payload.birth_date,
    )
    db.add(patient)
    db.flush()
    if tenant_id is not None:
        from app.services.patient_identity_service import ensure_patient_clinic_memberships
        selected_tenant = db.get(Tenant, tenant_id)
        if selected_tenant:
            ensure_patient_clinic_memberships(db, patient, selected_tenant)

    token = new_random_token()
    db.add(EmailVerificationToken(
        user_id=user.id, token=hash_opaque_token(token),
        expires_at=now_utc() + timedelta(days=2),
    ))
    db.commit()
    db.refresh(user)

    verify_url = f"{settings.PUBLIC_FRONTEND_URL}/verify-email?token={quote(token)}"
    background.add_task(send_email_verification, user.email, user.full_name, verify_url, user.id)

    log_activity(db, user_id=user.id, action="user.register_patient",
                 entity="user", entity_id=user.id,
                 metadata={"tenant_id": tenant_id}, request=request)
    return _issue_tokens(db, user, request)


@router.post("/register/admin", response_model=RegistrationAccepted, status_code=status.HTTP_202_ACCEPTED)
@limiter.limit("5/hour")
def register_admin(request: Request, payload: AdminRegisterRequest,
                   background: BackgroundTasks, db: Session = Depends(get_db)):
    """Provision a pending clinic and owner; activation happens only after email verification."""
    _ensure_public_registration_enabled(db)
    if not settings.ALLOW_PUBLIC_CLINIC_REGISTRATION:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public clinic registration is currently disabled",
        )
    if len(payload.password) < 12:
        raise HTTPException(422, "Password must contain at least 12 characters")
    if len(payload.full_name) < 2 or len(payload.clinic_name) < 2:
        raise HTTPException(422, "Owner and clinic names must contain at least 2 non-space characters")

    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        ZoneInfo(payload.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, "Unsupported timezone")
    if payload.default_currency.upper() not in {
        "USD", "EUR", "ARS", "MXN", "BRL", "CLP", "COP", "PEN", "UYU",
        "PYG", "BOB", "VES", "GBP", "CAD", "AUD", "CHF",
    }:
        raise HTTPException(422, "Unsupported currency")
    if payload.default_lang.lower() not in {"es", "en", "pt", "fr", "de", "it"}:
        raise HTTPException(422, "Unsupported language")

    slug_base = re.sub(r"[^a-z0-9]+", "-", payload.clinic_name.lower()).strip("-")[:48].strip("-")
    slug = f"{slug_base or 'clinic'}-{secrets.token_hex(3)}"
    token = new_random_token()
    try:
        tenant = Tenant(
            slug=slug,
            name=payload.clinic_name,
            plan="starter",
            status="pending_verification",
            contact_email=payload.email,
            address_line=payload.clinic_address,
            city=payload.clinic_city,
            country=payload.clinic_country,
            latitude=payload.clinic_lat,
            longitude=payload.clinic_lng,
            phone=payload.clinic_phone,
            timezone=payload.timezone,
            default_currency=payload.default_currency.upper(),
            default_lang=payload.default_lang.lower(),
            onboarding_completed=False,
        )
        db.add(tenant)
        db.flush()

        user = User(
            email=payload.email,
            full_name=payload.full_name,
            phone=payload.phone,
            hashed_password=hash_password(payload.password),
            role="admin",
            tenant_id=tenant.id,
            is_active=False,
            email_verified=False,
        )
        db.add(user)
        db.flush()
        db.add(EmailVerificationToken(
            user_id=user.id,
            token=hash_opaque_token(token),
            expires_at=now_utc() + timedelta(hours=24),
        ))
        db.commit()
        db.refresh(user)
        db.refresh(tenant)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Unable to reserve clinic name or email; retry registration")
    except Exception:
        db.rollback()
        raise

    verify_url = f"{settings.PUBLIC_FRONTEND_URL}/verify-email?token={quote(token)}"
    background.add_task(
        send_email_verification, user.email, user.full_name, verify_url,
        user.id, payload.default_lang.lower(),
    )
    log_activity(
        db, user_id=user.id, action="saas.clinic_registration_requested",
        entity="tenant", entity_id=tenant.id,
        metadata={"clinic_slug": slug}, request=request,
    )
    return RegistrationAccepted(
        detail="Registration received. Check your email to verify the address and activate your clinic."
    )


@router.post("/register/staff", response_model=Token, status_code=status.HTTP_201_CREATED)
def register_staff(request: Request, payload: StaffRegisterRequest,
                   background: BackgroundTasks, db: Session = Depends(get_db),
                   current_admin: User = Depends(get_current_active_user)):
    """Admin registers a staff member for their clinic."""
    from app.core.permissions import Role
    if current_admin.role != Role.ADMIN or current_admin.tenant_id is None:
        raise HTTPException(403, "Only a clinic administrator can register staff")

    if payload.role not in {"doctor", "receptionist", "nurse", "pharmacist"}:
        raise HTTPException(403, "This endpoint cannot create privileged system roles")

    from app.services.saas_billing_service import assert_plan_limit
    assert_plan_limit(db, current_admin.tenant_id, "staff")
    if payload.role == "doctor":
        assert_plan_limit(db, current_admin.tenant_id, "doctors")

    if payload.clinic_role_id is not None:
        clinic_role = db.query(ClinicRole).filter(
            ClinicRole.id == payload.clinic_role_id,
            ClinicRole.tenant_id == current_admin.tenant_id,
            ClinicRole.is_active.is_(True),
        ).first()
        if not clinic_role:
            raise HTTPException(400, "Clinic role must be active and belong to your clinic")

    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    user = User(
        email=payload.email, full_name=payload.full_name, phone=payload.phone,
        hashed_password=hash_password(payload.password), role=payload.role,
        tenant_id=current_admin.tenant_id,
        clinic_role_id=payload.clinic_role_id,
        is_active=True, email_verified=True,
    )
    db.add(user)
    db.flush()

    # Create doctor profile if role is doctor
    if payload.role == "doctor":
        from app.models import Doctor
        db.add(Doctor(user_id=user.id, tenant_id=current_admin.tenant_id))

    token = new_random_token()
    db.add(EmailVerificationToken(
        user_id=user.id, token=hash_opaque_token(token),
        expires_at=now_utc() + timedelta(days=7),
    ))
    db.commit()
    db.refresh(user)

    verify_url = f"{settings.PUBLIC_FRONTEND_URL}/verify-email?token={quote(token)}"
    background.add_task(send_email_verification, user.email, user.full_name, verify_url, user.id)

    log_activity(db, user_id=current_admin.id, action="user.register_staff",
                 entity="user", entity_id=user.id,
                 metadata={"role": payload.role, "registered_by": current_admin.id}, request=request)
    return _issue_tokens(db, user, request)


# Keep backward-compatible /register endpoint (defaults to patient)
@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/hour")
def register(request: Request, payload: RegisterRequest, background: BackgroundTasks,
             db: Session = Depends(get_db)):
    _ensure_public_registration_enabled(db)
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user = User(
        email=payload.email, full_name=payload.full_name, phone=payload.phone,
        hashed_password=hash_password(payload.password), role="patient",
    )
    db.add(user); db.flush()
    db.add(Patient(user_id=user.id))

    token = new_random_token()
    db.add(EmailVerificationToken(
        user_id=user.id, token=hash_opaque_token(token),
        expires_at=now_utc() + timedelta(days=2),
    ))
    db.commit(); db.refresh(user)

    verify_url = f"{settings.PUBLIC_FRONTEND_URL}/verify-email?token={quote(token)}"
    background.add_task(send_email_verification, user.email, user.full_name, verify_url, user.id)

    log_activity(db, user_id=user.id, action="user.register",
                 entity="user", entity_id=user.id, request=request)
    return _issue_tokens(db, user, request)


@router.post("/login", response_model=Token)
@limiter.limit(settings.RATE_LIMIT_LOGIN)
def login(request: Request, payload: LoginWith2FA, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).with_for_update().first()
    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    if not user or user.deleted_at is not None:
        raise invalid
    if user.is_blocked:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "User is blocked")
    if user.locked_until and user.locked_until > now_utc():
        raise HTTPException(status.HTTP_423_LOCKED, "Account temporarily locked")
    if not verify_password(payload.password, user.hashed_password):
        _record_failed_login(db, user)
        raise invalid
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Inactive user")
    login_tenant_id = (
        getattr(user, "active_tenant_id", None) or user.tenant_id
        if user.role == Role.PATIENT else user.tenant_id
    )
    if user.role != Role.SUPERADMIN and login_tenant_id is not None:
        tenant = db.get(Tenant, login_tenant_id)
        if not tenant or tenant.status != "active":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Clinic is not active")

    # Enforce MFA from both sources: a stale False user flag must not bypass
    # an enabled authenticator row, and a stale True flag must fail closed.
    try:
        if user.two_factor_enabled or totp_service.is_enabled(db, user):
            if not payload.totp_code:
                _record_failed_login(db, user)
                raise HTTPException(401, "TOTP code required")
            if not totp_service.verify_code(db, user, payload.totp_code):
                _record_failed_login(db, user)
                raise HTTPException(401, "Invalid TOTP code")
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail="Authenticator encryption is unavailable; contact the system administrator",
        ) from exc

    user.failed_login_attempts = 0
    user.locked_until = None
    user.token_version = (user.token_version or 0) + 1
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user.id, RefreshToken.revoked.is_(False)
    ).update({"revoked": True})
    db.commit()
    db.refresh(user)
    log_activity(db, user_id=user.id, action="user.login",
                 entity="user", entity_id=user.id, request=request)
    return _issue_tokens(db, user, request, token_version=user.token_version)


@router.post("/refresh", response_model=Token)
@limiter.limit("60/hour")
def refresh(request: Request, payload: RefreshRequest, db: Session = Depends(get_db)):
    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    try:
        data = decode_token(payload.refresh_token)
        if data.get("type") != "refresh":
            raise invalid
        jti = data.get("jti")
    except Exception:
        raise invalid
    rt = db.query(RefreshToken).filter(
        RefreshToken.jti == jti
    ).with_for_update().first()
    if not rt or rt.revoked or _aware(rt.expires_at) < now_utc():
        raise invalid
    if str(data.get("sub")) != str(rt.user_id):
        raise invalid
    user = db.get(User, rt.user_id)
    if (
        not user or not user.is_active or user.deleted_at is not None
        or user.is_blocked
    ):
        raise invalid
    refresh_tenant_id = (
        getattr(user, "active_tenant_id", None) or user.tenant_id
        if user.role == Role.PATIENT else user.tenant_id
    )
    if user.role != Role.SUPERADMIN and refresh_tenant_id is not None:
        tenant = db.get(Tenant, refresh_tenant_id)
        if not tenant or tenant.status != "active":
            raise invalid
    iat_tv = data.get("tv", 0)
    if iat_tv != getattr(user, "token_version", 0):
        raise invalid
    rt.revoked = True
    new_jti_val = new_jti()
    rt.replaced_by = new_jti_val
    new_refresh, expires_at = create_refresh_token(
        user.id, new_jti_val, token_version=user.token_version
    )
    db.add(RefreshToken(
        user_id=user.id, jti=new_jti_val, expires_at=expires_at,
        user_agent=(request.headers.get("user-agent") if request else None),
        ip=(request.client.host if request and request.client else None),
    ))
    db.commit()
    token_tenant_id = (
        getattr(user, "active_tenant_id", None) or user.tenant_id
        if user.role == Role.PATIENT else user.tenant_id
    )
    selected_tenant = db.get(Tenant, token_tenant_id) if token_tenant_id is not None else None
    return Token(
        access_token=create_access_token(
            user.id, user.role, token_tenant_id,
            token_version=user.token_version,
            tenant_slug=selected_tenant.slug if selected_tenant else None,
        ),
        refresh_token=new_refresh,
    )


@router.post("/logout", status_code=204)
@limiter.limit("60/hour")
def logout(request: Request, payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        data = decode_token(payload.refresh_token)
        if data.get("type") != "refresh":
            return
        jti = data.get("jti")
        user_id = int(data.get("sub"))
    except Exception:
        return
    user = db.query(User).filter(User.id == user_id).with_for_update().first()
    rt = db.query(RefreshToken).filter(
        RefreshToken.jti == jti, RefreshToken.user_id == user_id
    ).with_for_update().first()
    if (
        not user or not rt or rt.revoked
        or _aware(rt.expires_at) < now_utc()
        or data.get("tv", 0) != getattr(user, "token_version", 0)
    ):
        return
    # Invalidate the access token too, not only the refresh token.
    user.token_version = (user.token_version or 0) + 1
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user.id,
        RefreshToken.revoked.is_(False),
    ).update({"revoked": True}, synchronize_session=False)
    db.commit()
    log_activity(db, user_id=user.id, action="user.logout",
                 entity="user", entity_id=user.id, request=request)


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/password/change", status_code=200)
@limiter.limit("5/hour")
def password_change(
    payload: PasswordChangeRequest,
    request: Request,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    locked_user = db.query(User).filter(User.id == user.id).with_for_update().first()
    if not locked_user:
        raise HTTPException(404, "User not found")
    if not verify_password(payload.current_password, locked_user.hashed_password):
        raise HTTPException(400, "Current password is incorrect")
    if verify_password(payload.new_password, locked_user.hashed_password):
        raise HTTPException(400, "New password must differ from current password")

    locked_user.hashed_password = hash_password(payload.new_password)
    locked_user.failed_login_attempts = 0
    locked_user.locked_until = None
    locked_user.token_version = (locked_user.token_version or 0) + 1
    # A password change also invalidates every outstanding emailed reset link.
    # Otherwise a link issued before the change could still take over the account.
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == locked_user.id,
        PasswordResetToken.used.is_(False),
    ).update({"used": True}, synchronize_session=False)
    db.query(RefreshToken).filter(
        RefreshToken.user_id == locked_user.id,
        RefreshToken.revoked.is_(False),
    ).update({"revoked": True}, synchronize_session=False)
    db.commit()
    log_activity(
        db, user_id=locked_user.id, action="user.password_changed",
        entity="user", entity_id=locked_user.id, request=request,
    )
    return {"detail": "Password updated; sign in again"}


@router.post("/password/forgot", status_code=202)
@limiter.limit("5/hour")
def password_forgot(request: Request, payload: PasswordResetRequest,
                    background: BackgroundTasks, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if user and user.deleted_at is None and user.is_active and not user.is_blocked:
        token = new_random_token()
        db.add(PasswordResetToken(
            user_id=user.id, token=hash_opaque_token(token), expires_at=now_utc() + timedelta(hours=1),
        ))
        db.commit()
        url = f"{settings.PUBLIC_FRONTEND_URL}/reset-password?token={quote(token)}"
        background.add_task(send_password_reset, user.email, user.full_name, url, user.id)
    return {"detail": "If the email exists, a reset link was sent"}


@router.post("/password/reset", status_code=200)
@limiter.limit("10/hour")
def password_reset(payload: PasswordResetConfirm, request: Request, db: Session = Depends(get_db)):
    # Read the owner id first, then always lock the user before locking any
    # reset-token row. This consistent lock order serializes resets without
    # deadlocking when two different outstanding links are used concurrently.
    token_candidates = [hash_opaque_token(payload.token), payload.token]  # second value supports links issued before token hashing
    token_owner = db.query(PasswordResetToken.user_id).filter(
        PasswordResetToken.token.in_(token_candidates)
    ).scalar()
    if token_owner is None:
        raise HTTPException(400, "Invalid or expired token")

    user = db.query(User).filter(User.id == token_owner).with_for_update().first()
    if not user or user.deleted_at is not None or not user.is_active or user.is_blocked:
        raise HTTPException(400, "Invalid token")

    # Re-read and lock after acquiring the per-user lock: another reset may
    # have consumed this link while this request was waiting.
    tok = db.query(PasswordResetToken).filter(
        PasswordResetToken.token.in_(token_candidates),
        PasswordResetToken.user_id == user.id,
    ).with_for_update().first()
    if not tok or tok.used or _aware(tok.expires_at) < now_utc():
        raise HTTPException(400, "Invalid or expired token")

    user.hashed_password = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    # Invalidate every access/refresh token issued before this password change.
    user.token_version = (user.token_version or 0) + 1
    # A successful reset consumes every outstanding reset link for this user.
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used.is_(False),
    ).update({"used": True}, synchronize_session=False)
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user.id,
        RefreshToken.revoked.is_(False),
    ).update({"revoked": True}, synchronize_session=False)
    db.commit()
    log_activity(db, user_id=user.id, action="user.password_reset",
                 entity="user", entity_id=user.id, request=request)
    return {"detail": "Password updated"}


@router.post("/email/verify", status_code=200)
@limiter.limit("10/hour")
def email_verify(request: Request, payload: EmailVerifyConfirm, db: Session = Depends(get_db)):
    token_candidates = [hash_opaque_token(payload.token), payload.token]
    tok = db.query(EmailVerificationToken).filter(
        EmailVerificationToken.token.in_(token_candidates)
    ).with_for_update().first()
    if not tok or tok.used or _aware(tok.expires_at) < now_utc():
        raise HTTPException(400, "Invalid or expired token")
    user = db.query(User).filter(User.id == tok.user_id).with_for_update().first()
    if not user or user.deleted_at is not None:
        raise HTTPException(400, "Invalid token")
    user.email_verified = True
    tok.used = True
    if user.role == Role.ADMIN and user.tenant_id is not None:
        tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).with_for_update().first()
        if tenant and tenant.status == "pending_verification" and not user.is_blocked:
            user.is_active = True
            tenant.status = "active"
    db.commit()
    log_activity(
        db, user_id=user.id, action="user.email_verified",
        entity="user", entity_id=user.id, request=request,
    )
    return {"detail": "Email verified"}


@router.post("/email/resend", response_model=RegistrationAccepted, status_code=202)
@limiter.limit("3/hour")
def resend_email_verification(
    request: Request,
    payload: EmailVerificationResendRequest,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Resend verification without revealing whether an email is registered."""
    generic = RegistrationAccepted(
        detail="If the account needs verification, a new link will be sent."
    )
    user = db.query(User).filter(User.email == payload.email).with_for_update().first()
    if not user or user.email_verified or user.deleted_at is not None:
        return generic
    lang = settings.DEFAULT_LANG
    if user.role == Role.ADMIN and user.tenant_id is not None:
        tenant = db.get(Tenant, user.tenant_id)
        if not tenant or tenant.status != "pending_verification":
            return generic
        lang = tenant.default_lang or settings.DEFAULT_LANG

    db.query(EmailVerificationToken).filter(
        EmailVerificationToken.user_id == user.id,
        EmailVerificationToken.used.is_(False),
    ).update({"used": True}, synchronize_session=False)
    token = new_random_token()
    db.add(EmailVerificationToken(
        user_id=user.id,
        token=hash_opaque_token(token),
        expires_at=now_utc() + timedelta(hours=24),
    ))
    db.commit()
    verify_url = f"{settings.PUBLIC_FRONTEND_URL}/verify-email?token={quote(token)}"
    background.add_task(
        send_email_verification, user.email, user.full_name, verify_url, user.id, lang
    )
    return generic


@router.get("/me", response_model=UserMeOut)
def me(user: User = Depends(get_current_active_user),
       db: Session = Depends(get_db)):
    perms = []
    if user.role != Role.SUPERADMIN:
        from app.api.v1.dependencies.auth import get_role_permission_map
        for resource, flags in get_role_permission_map(user, db).items():
            perms.append({"resource": resource, **flags})
    clinic_role_name = None
    if user.clinic_role_id:
        cr = db.get(ClinicRole, user.clinic_role_id)
        clinic_role_name = cr.name if cr and cr.is_active else None
    return UserMeOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        clinic_role_id=user.clinic_role_id,
        permissions=perms,
        clinic_role_name=clinic_role_name,
    )
