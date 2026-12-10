from datetime import timedelta

import pyotp

from app.core.security import (
    create_access_token, create_refresh_token, hash_password, new_jti,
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
