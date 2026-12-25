from datetime import timedelta
from uuid import uuid4

import pyotp

from app.core.security import (
    create_access_token, create_refresh_token, hash_opaque_token, hash_password, new_jti,
    now_utc, verify_password,
)
from app.database.database import SessionLocal
from app.models import (
    PasswordResetToken, RefreshToken, TwoFactorSecret, User,
)


def test_admin_login(client, admin_token):
    assert admin_token


def test_long_password_hash_and_verify():
    password = "a" * 100
    hashed = hash_password(password)
    assert verify_password(password, hashed)


def test_long_passwords_with_same_first_72_bytes_do_not_collide():
    first = "a" * 72 + "first-suffix"
    second = "a" * 72 + "second-suffix"
    hashed = hash_password(first)

    assert verify_password(first, hashed)
    assert not verify_password(second, hashed)


def test_long_unicode_password_is_verified_without_utf8_truncation():
    password = "á" * 40  # 80 UTF-8 bytes, not 40.
    hashed = hash_password(password)

    assert verify_password(password, hashed)
    assert not verify_password(password[:-1] + "b", hashed)


def test_legacy_bcrypt_hash_remains_compatible_without_truncation():
    from app.core.security import pwd_context

    legacy_password = "legacy-password-123"
    legacy_hash = pwd_context.hash(legacy_password)

    assert verify_password(legacy_password, legacy_hash)
    assert not verify_password(legacy_password + "x" * 80, legacy_hash)


def test_register_and_login(client):
    r = client.post("/api/v1/auth/register", json={
        "email": "newuser@clinic.app",
        "password": "Strong123!",
        "full_name": "New User",
    })
    assert r.status_code in (200, 201), r.text
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "newuser@clinic.app", "password": "Strong123!"},
    )
    assert r.status_code == 200, r.text
    assert "access_token" in r.json()


def test_login_wrong_password(client):
    import os
    r = client.post(
        "/api/v1/auth/login",
        json={"email": os.environ["FIRST_ADMIN_EMAIL"], "password": "WrongPass123!"},
    )
    assert r.status_code in (401, 403)


def test_new_login_invalidates_previous_session(client):
    """Single-session-per-account: logging in again must invalidate the
    previous access + refresh tokens (old device is logged out)."""
    email = "single-session@clinic.app"
    password = "Strong123!"
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": password, "full_name": "Single Session",
    })
    assert r.status_code in (200, 201), r.text

    first = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert first.status_code == 200, first.text
    first_access = first.json()["access_token"]
    first_refresh = first.json()["refresh_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {first_access}"})
    assert me.status_code == 200

    second = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert second.status_code == 200, second.text

    old_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {first_access}"})
    assert old_me.status_code == 401, "old access token must be invalid after re-login"

    stale_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": first_refresh},
    )
    assert stale_refresh.status_code == 401, "old refresh token must be invalid after re-login"

    new_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": second.json()["refresh_token"]},
    )
    assert new_refresh.status_code == 200, new_refresh.text
    new_me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {new_refresh.json()['access_token']}"},
    )
    assert new_me.status_code == 200



def test_public_admin_registration_is_disabled_by_default(client):
    from app.core.rate_limit import limiter
    limiter._storage.reset()
    response = client.post("/api/v1/auth/register/admin", json={
        "email": "new-clinic-admin@clinic.app",
        "password": "Strong123!",
        "full_name": "New Clinic Admin",
        "clinic_name": "New Clinic",
    })

    assert response.status_code == 403
    assert response.json()["detail"] == "Public clinic registration is currently disabled"



def test_login_requires_totp_when_factor_is_enabled_but_user_flag_is_stale(client):
    db = SessionLocal()
    email = "2fa-stale-flag@clinic.app"
    password = "Strong123!"
    try:
        user = User(
            email=email,
            full_name="Stale MFA Flag",
            hashed_password=hash_password(password),
            role="admin",
            is_active=True,
            two_factor_enabled=False,
        )
        db.add(user)
        db.flush()
        secret = pyotp.random_base32()
        db.add(TwoFactorSecret(
            user_id=user.id,
            secret=secret,
            enabled=True,
            backup_codes="[]",
        ))
        db.commit()

        response = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )

        assert response.status_code == 401
        assert response.json()["detail"] == "TOTP code required"
    finally:
        db.query(TwoFactorSecret).filter(
            TwoFactorSecret.user_id == db.query(User).filter(User.email == email).first().id
        ).delete() if db.query(User).filter(User.email == email).first() else None
        db.query(User).filter(User.email == email).delete()
        db.commit()
        db.close()



def test_password_reset_invalidates_sessions_and_all_outstanding_reset_links(client):
    email = "password-reset-revocation@clinic.app"
    old_password = "OldStrong123!"
    db = SessionLocal()
    try:
        user = User(
            email=email,
            full_name="Password Reset Revocation",
            hashed_password=hash_password(old_password),
            role="admin",
            is_active=True,
            token_version=3,
        )
        db.add(user)
        db.flush()

        access = create_access_token(
            user.id, user.role, user.tenant_id, token_version=user.token_version
        )
        refresh_jti = new_jti()
        refresh, refresh_expires = create_refresh_token(
            user.id, refresh_jti, token_version=user.token_version
        )
        db.add(RefreshToken(
            user_id=user.id, jti=refresh_jti, expires_at=refresh_expires
        ))

        reset_token = "reset-link-primary-test-token"
        second_reset_token = "reset-link-secondary-test-token"
        expires_at = now_utc() + timedelta(hours=1)
        db.add_all([
            PasswordResetToken(
                user_id=user.id, token=reset_token, expires_at=expires_at
            ),
            PasswordResetToken(
                user_id=user.id, token=second_reset_token, expires_at=expires_at
            ),
        ])
        db.commit()
    finally:
        db.close()

    response = client.post("/api/v1/auth/password/reset", json={
        "token": reset_token,
        "new_password": "NewStrong123!",
    })
    assert response.status_code == 200, response.text

    old_access_response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access}"},
    )
    assert old_access_response.status_code == 401

    old_refresh_response = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh}
    )
    assert old_refresh_response.status_code == 401

    reused_reset_response = client.post("/api/v1/auth/password/reset", json={
        "token": second_reset_token,
        "new_password": "AnotherStrong123!",
    })
    assert reused_reset_response.status_code == 400

    new_login = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": "NewStrong123!",
    })
    assert new_login.status_code == 200, new_login.text


def test_authenticated_password_change_invalidates_existing_sessions(client):
    email = f"password-change-{uuid4().hex}@clinic.app"
    old_password = "OldStrong123!"
    new_password = "NewStrong456!"
    registered = client.post("/api/v1/auth/register", json={
        "email": email,
        "password": old_password,
        "full_name": "Password Change User",
    })
    assert registered.status_code in (200, 201), registered.text

    login = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": old_password,
    })
    assert login.status_code == 200, login.text
    access_token = login.json()["access_token"]
    refresh_token = login.json()["refresh_token"]
    headers = {"Authorization": f"Bearer {access_token}"}

    wrong_current = client.post("/api/v1/auth/password/change", headers=headers, json={
        "current_password": "WrongPassword123!",
        "new_password": new_password,
    })
    assert wrong_current.status_code == 400

    changed = client.post("/api/v1/auth/password/change", headers=headers, json={
        "current_password": old_password,
        "new_password": new_password,
    })
    assert changed.status_code == 200, changed.text

    stale_access = client.get("/api/v1/auth/me", headers=headers)
    assert stale_access.status_code == 401
    stale_refresh = client.post("/api/v1/auth/refresh", json={
        "refresh_token": refresh_token,
    })
    assert stale_refresh.status_code == 401

    old_login = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": old_password,
    })
    assert old_login.status_code in (400, 401, 403)

    new_login = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": new_password,
    })
    assert new_login.status_code == 200, new_login.text



def test_staff_registration_cannot_grant_admin_role(client, admin_token):
    response = client.post(
        "/api/v1/auth/register/staff",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "email": f"forbidden-admin-{uuid4().hex}@clinic.app",
            "full_name": "Forbidden Admin",
            "password": "Strong123!",
            "role": "admin",
        },
    )

    # The request schema rejects privileged roles before a user can be created.
    assert response.status_code == 422, response.text


def test_failed_login_attempt_counter_is_persisted(client):
    email = f"failed-login-{uuid4().hex}@clinic.app"
    db = SessionLocal()
    try:
        user = User(
            email=email,
            full_name="Failed Login Counter",
            hashed_password=hash_password("CorrectPassword123!"),
            role="patient",
            is_active=True,
            failed_login_attempts=0,
        )
        db.add(user)
        db.commit()
        user_id = user.id
    finally:
        db.close()

    response = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": "WrongPassword123!",
    })
    assert response.status_code == 401

    db = SessionLocal()
    try:
        persisted = db.get(User, user_id)
        assert persisted.failed_login_attempts == 1
    finally:
        db.query(User).filter(User.id == user_id).delete()
        db.commit()
        db.close()


def test_refresh_token_is_single_use(client):
    email = f"refresh-single-use-{uuid4().hex}@clinic.app"
    password = "Strong123!"
    registered = client.post("/api/v1/auth/register", json={
        "email": email,
        "password": password,
        "full_name": "Refresh Single Use",
    })
    assert registered.status_code in (200, 201), registered.text

    login = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": password,
    })
    assert login.status_code == 200, login.text
    original_refresh = login.json()["refresh_token"]

    rotated = client.post("/api/v1/auth/refresh", json={
        "refresh_token": original_refresh,
    })
    assert rotated.status_code == 200, rotated.text

    replay = client.post("/api/v1/auth/refresh", json={
        "refresh_token": original_refresh,
    })
    assert replay.status_code == 401



def test_totp_code_cannot_be_reused_in_the_same_time_step():
    email = f"totp-replay-{uuid4().hex}@clinic.app"
    db = SessionLocal()
    try:
        user = User(
            email=email,
            full_name="TOTP Replay Guard",
            hashed_password=hash_password("Strong123!"),
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.flush()
        secret = pyotp.random_base32()
        db.add(TwoFactorSecret(
            user_id=user.id,
            secret=secret,
            enabled=True,
            backup_codes="[]",
        ))
        db.commit()

        code = pyotp.TOTP(secret).now()
        from app.services import totp_service

        assert totp_service.verify_code(db, user, code) is True
        assert totp_service.verify_code(db, user, code) is False
    finally:
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            db.delete(existing)
            db.commit()
        db.close()


def test_access_token_tenant_claim_must_match_current_user_tenant(client):
    db = SessionLocal()
    email = f"tenant-claim-{uuid4().hex}@clinic.app"
    try:
        from app.models import Tenant
        tenant = Tenant(
            slug=f"tenant-claim-{uuid4().hex[:12]}",
            name="Tenant Claim Test",
            status="active",
        )
        db.add(tenant)
        db.flush()
        user = User(
            email=email,
            full_name="Tenant Claim User",
            hashed_password=hash_password("Strong123!"),
            role="admin",
            tenant_id=tenant.id,
            is_active=True,
        )
        db.add(user)
        db.commit()
        token = create_access_token(user.id, user.role, tenant.id + 1000, 0)
    finally:
        db.close()

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401



def test_logout_invalidates_access_and_refresh_tokens(client):
    email = f"logout-revoke-{uuid4().hex}@clinic.app"
    password = "LogoutStrong123!"
    registered = client.post("/api/v1/auth/register", json={
        "email": email, "password": password, "full_name": "Logout Revocation",
    })
    assert registered.status_code in (200, 201), registered.text

    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": password,
    })
    assert login.status_code == 200, login.text
    access = login.json()["access_token"]
    refresh = login.json()["refresh_token"]

    logout = client.post("/api/v1/auth/logout", json={"refresh_token": refresh})
    assert logout.status_code == 204

    old_access = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"}
    )
    assert old_access.status_code == 401
    old_refresh = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh}
    )
    assert old_refresh.status_code == 401


def test_enabling_two_factor_invalidates_existing_sessions(client):
    from urllib.parse import parse_qs, urlparse

    email = f"2fa-session-revoke-{uuid4().hex}@clinic.app"
    password = "Secure2FA123!"
    db = SessionLocal()
    try:
        user = User(
            email=email,
            full_name="MFA Session Revocation",
            hashed_password=hash_password(password),
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.commit()
    finally:
        db.close()

    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": password,
    })
    assert login.status_code == 200, login.text
    access = login.json()["access_token"]
    refresh = login.json()["refresh_token"]
    headers = {"Authorization": f"Bearer {access}"}

    setup = client.post("/api/v1/auth/2fa/setup", headers=headers, json={})
    assert setup.status_code == 200, setup.text
    secret = parse_qs(urlparse(setup.json()["otpauth_url"]).query)["secret"][0]
    code = pyotp.TOTP(secret).now()

    confirmed = client.post(
        "/api/v1/auth/2fa/confirm",
        headers=headers,
        json={"code": code},
    )
    assert confirmed.status_code == 200, confirmed.text

    stale_access = client.get("/api/v1/auth/me", headers=headers)
    assert stale_access.status_code == 401
    stale_refresh = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh}
    )
    assert stale_refresh.status_code == 401


def test_user_role_change_invalidates_existing_sessions(client, admin_token):
    email = f"role-session-revoke-{uuid4().hex}@clinic.app"
    created = client.post("/api/v1/staff", headers={
        "Authorization": f"Bearer {admin_token}",
    }, json={
        "email": email,
        "full_name": "Role Session Revocation",
        "password": "SecureRole123!",
        "role": "nurse",
    })
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]

    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": "SecureRole123!",
    })
    assert login.status_code == 200, login.text
    access = login.json()["access_token"]
    refresh = login.json()["refresh_token"]

    changed = client.patch(
        f"/api/v1/users/{user_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"role": "receptionist"},
    )
    assert changed.status_code == 200, changed.text

    old_access = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access}"},
    )
    assert old_access.status_code == 401
    old_refresh = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh}
    )
    assert old_refresh.status_code == 401



def test_password_reset_tokens_are_stored_as_sha256_digests(client):
    email = f"reset-digest-{uuid4().hex}@clinic.app"
    db = SessionLocal()
    try:
        user = User(
            email=email,
            full_name="Reset Digest",
            hashed_password=hash_password("SecureReset123!"),
            role="patient",
            is_active=True,
        )
        db.add(user)
        db.commit()
        user_id = user.id
    finally:
        db.close()

    response = client.post("/api/v1/auth/password/forgot", json={"email": email})
    assert response.status_code == 202, response.text

    db = SessionLocal()
    try:
        token = db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user_id
        ).order_by(PasswordResetToken.id.desc()).first()
        assert token is not None
        assert len(token.token) == 64
        assert all(char in "0123456789abcdef" for char in token.token)
    finally:
        db.close()



def test_password_change_invalidates_outstanding_reset_links(client):
    email = f"password-change-reset-link-{uuid4().hex}@clinic.app"
    old_password = "BeforeChange123!"
    reset_token = f"outstanding-reset-{uuid4().hex}"
    db = SessionLocal()
    try:
        user = User(
            email=email,
            full_name="Password Change Reset Link",
            hashed_password=hash_password(old_password),
            role="patient",
            is_active=True,
        )
        db.add(user)
        db.flush()
        db.add(PasswordResetToken(
            user_id=user.id,
            token=hash_opaque_token(reset_token),
            expires_at=now_utc() + timedelta(hours=1),
            used=False,
        ))
        db.commit()
    finally:
        db.close()

    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": old_password,
    })
    assert login.status_code == 200, login.text

    changed = client.post(
        "/api/v1/auth/password/change",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        json={
            "current_password": old_password,
            "new_password": "AfterChange456!",
        },
    )
    assert changed.status_code == 200, changed.text

    db = SessionLocal()
    try:
        stored = db.query(PasswordResetToken).filter(
            PasswordResetToken.token == hash_opaque_token(reset_token)
        ).one()
        assert stored.used is True
    finally:
        db.close()

    replay = client.post("/api/v1/auth/password/reset", json={
        "token": reset_token,
        "new_password": "AttackerPassword789!",
    })
    assert replay.status_code == 400



def test_public_clinic_registration_requires_verification_and_onboarding(client, monkeypatch):
    from app.core.rate_limit import limiter
    limiter._storage.reset()
    from app.config.settings import settings
    from app.models import EmailVerificationToken, Tenant
    from app.core.security import hash_opaque_token
    from app.database.database import SessionLocal
    import app.api.v1.endpoints.auth as auth_module

    monkeypatch.setattr(settings, "ALLOW_PUBLIC_CLINIC_REGISTRATION", True)
    monkeypatch.setattr(auth_module, "new_random_token", lambda: "clinic-owner-verification-token")
    response = client.post("/api/v1/auth/register/admin", json={
        "email": "Clinic.Owner@Example.com",
        "password": "VeryStrongPassword123!",
        "full_name": "Clinic Owner",
        "clinic_name": "Northside Medical",
        "clinic_city": "Boston",
        "clinic_country": "US",
        "timezone": "America/New_York",
        "default_currency": "USD",
        "default_lang": "en",
    })
    assert response.status_code == 202, response.text
    assert "access_token" not in response.json()
    duplicate_email = client.post("/api/v1/auth/register/admin", json={
        "email": "clinic.owner@example.com",
        "password": "VeryStrongPassword123!",
        "full_name": "Another Owner",
        "clinic_name": "Duplicate Email Clinic",
    })
    assert duplicate_email.status_code == 409

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "clinic.owner@example.com").one()
        tenant = db.get(Tenant, user.tenant_id)
        tenant_slug = tenant.slug
        assert user.role == "admin"
        assert user.is_active is False
        assert user.email_verified is False
        assert tenant.status == "pending_verification"
        assert tenant.onboarding_completed is False
        assert tenant.timezone == "America/New_York"
        assert db.query(EmailVerificationToken).filter(
            EmailVerificationToken.user_id == user.id,
            EmailVerificationToken.token == hash_opaque_token("clinic-owner-verification-token"),
            EmailVerificationToken.used.is_(False),
        ).count() == 1
    finally:
        db.close()

    pending_tenant = client.get("/api/v1/tenants/current", headers={"X-Tenant-Slug": tenant_slug})
    assert pending_tenant.status_code == 404
    before_verify = client.post("/api/v1/auth/login", json={
        "email": "clinic.owner@example.com",
        "password": "VeryStrongPassword123!",
    })
    assert before_verify.status_code == 403

    verified = client.post("/api/v1/auth/email/verify", json={
        "token": "clinic-owner-verification-token",
    })
    assert verified.status_code == 200, verified.text
    replay = client.post("/api/v1/auth/email/verify", json={"token": "clinic-owner-verification-token"})
    assert replay.status_code == 400
    active_tenant = client.get("/api/v1/tenants/current", headers={"X-Tenant-Slug": tenant_slug})
    assert active_tenant.status_code == 200

    login = client.post("/api/v1/auth/login", json={
        "email": "clinic.owner@example.com",
        "password": "VeryStrongPassword123!",
    })
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    onboarding = client.get(
        "/api/v1/tenants/onboarding",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert onboarding.status_code == 200, onboarding.text
    assert onboarding.json()["onboarding_completed"] is False

    completed = client.put(
        "/api/v1/tenants/onboarding",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Northside Medical Center",
            "timezone": "America/New_York",
            "default_currency": "USD",
            "default_lang": "en",
            "address_line": "100 Main Street",
            "city": "Boston",
            "country": "US",
            "phone": "+1 617 555 0100",
        },
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["onboarding_completed"] is True
    from app.models import Location
    db = SessionLocal()
    try:
        first_locations = db.query(Location).filter(Location.tenant_id == completed.json()["tenant_id"]).all()
        assert len(first_locations) == 1
        assert first_locations[0].timezone == "America/New_York"
        assert first_locations[0].name.startswith("Northside Medical Center")
    finally:
        db.close()
    repeated = client.put(
        "/api/v1/tenants/onboarding",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Northside Medical Center",
            "timezone": "America/New_York",
            "default_currency": "USD",
            "default_lang": "en",
        },
    )
    assert repeated.status_code == 200
    db = SessionLocal()
    try:
        assert db.query(Location).filter(Location.tenant_id == completed.json()["tenant_id"]).count() == 1
    finally:
        db.close()


def test_clinic_registration_validates_timezone_currency_and_coordinates(client, monkeypatch):
    from app.core.rate_limit import limiter
    limiter._storage.reset()
    from app.config.settings import settings
    monkeypatch.setattr(settings, "ALLOW_PUBLIC_CLINIC_REGISTRATION", True)
    base = {
        "email": "invalid-clinic@example.com",
        "password": "VeryStrongPassword123!",
        "full_name": "Clinic Owner",
        "clinic_name": "Invalid Clinic",
    }
    bad_timezone = client.post("/api/v1/auth/register/admin", json={**base, "timezone": "Mars/Olympus"})
    assert bad_timezone.status_code == 422
    bad_currency = client.post("/api/v1/auth/register/admin", json={**base, "default_currency": "FAKE"})
    assert bad_currency.status_code == 422
    bad_coordinates = client.post("/api/v1/auth/register/admin", json={**base, "clinic_lat": 120})
    assert bad_coordinates.status_code == 422


def test_email_verification_resend_is_generic_and_invalidates_previous_token(client, monkeypatch):
    from app.core.rate_limit import limiter
    limiter._storage.reset()
    from app.config.settings import settings
    from app.models import EmailVerificationToken, User
    from app.database.database import SessionLocal

    monkeypatch.setattr(settings, "ALLOW_PUBLIC_CLINIC_REGISTRATION", True)
    registered = client.post("/api/v1/auth/register/admin", json={
        "email": "resend-clinic@example.com",
        "password": "VeryStrongPassword123!",
        "full_name": "Clinic Owner",
        "clinic_name": "Resend Clinic",
    })
    assert registered.status_code == 202, registered.text

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "resend-clinic@example.com").one()
        old_token = db.query(EmailVerificationToken).filter(
            EmailVerificationToken.user_id == user.id,
            EmailVerificationToken.used.is_(False),
        ).one()
        old_token_id = old_token.id
    finally:
        db.close()

    resent = client.post("/api/v1/auth/email/resend", json={"email": "resend-clinic@example.com"})
    unknown = client.post("/api/v1/auth/email/resend", json={"email": "unknown@example.com"})
    assert resent.status_code == 202
    assert resent.json() == unknown.json()

    db = SessionLocal()
    try:
        invalidated = db.get(EmailVerificationToken, old_token_id)
        assert invalidated is not None and invalidated.used is True
        replacements = db.query(EmailVerificationToken).filter(
            EmailVerificationToken.user_id == user.id,
            EmailVerificationToken.used.is_(False),
        ).all()
        assert len(replacements) == 1
    finally:
        db.close()


def test_patient_cannot_use_tenant_onboarding_endpoint(client):
    registered = client.post("/api/v1/auth/register/patient", json={
        "email": "patient-onboarding-denied@example.com",
        "password": "Strong123!",
        "full_name": "Patient User",
    })
    assert registered.status_code == 201, registered.text
    response = client.get(
        "/api/v1/tenants/onboarding",
        headers={"Authorization": f"Bearer {registered.json()['access_token']}"},
    )
    assert response.status_code == 403

def test_email_verification_does_not_activate_blocked_clinic_owner(client):
    from app.core.rate_limit import limiter
    from app.core.security import hash_opaque_token
    from app.models import EmailVerificationToken, Tenant

    limiter._storage.reset()
    email = f"blocked-owner-{uuid4().hex}@clinic.app"
    token = f"blocked-owner-token-{uuid4().hex}"
    db = SessionLocal()
    try:
        tenant = Tenant(
            slug=f"blocked-owner-{uuid4().hex[:12]}",
            name="Blocked Owner Clinic",
            status="pending_verification",
            onboarding_completed=False,
        )
        db.add(tenant)
        db.flush()
        user = User(
            email=email,
            full_name="Blocked Clinic Owner",
            hashed_password=hash_password("VeryStrongPassword123!"),
            role="admin",
            tenant_id=tenant.id,
            is_active=False,
            is_blocked=True,
            email_verified=False,
        )
        db.add(user)
        db.flush()
        db.add(EmailVerificationToken(
            user_id=user.id,
            token=hash_opaque_token(token),
            expires_at=now_utc() + timedelta(hours=24),
        ))
        tenant_id, user_id = tenant.id, user.id
        db.commit()
    finally:
        db.close()

    response = client.post("/api/v1/auth/email/verify", json={"token": token})
    assert response.status_code == 200, response.text

    db = SessionLocal()
    try:
        persisted_user = db.get(User, user_id)
        persisted_tenant = db.get(Tenant, tenant_id)
        assert persisted_user.email_verified is True
        assert persisted_user.is_active is False
        assert persisted_user.is_blocked is True
        assert persisted_tenant.status == "pending_verification"
    finally:
        db.close()
