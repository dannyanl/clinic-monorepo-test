import pyotp

from app.core.security import hash_password, verify_password
from app.database.database import SessionLocal
from app.models import TwoFactorSecret, User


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
