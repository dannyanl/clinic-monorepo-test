import json
import time

import pyotp
import pytest
from passlib.hash import bcrypt

from app.core.security import hash_password
from app.models import TwoFactorSecret, User
from app.services import totp_service
from app.database.database import SessionLocal


def _staff_user(db, email):
    user = User(
        email=email,
        hashed_password=hash_password("Strong123!"),
        full_name="2FA Test User",
        role="admin",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _totp(db, row):
    return pyotp.TOTP(totp_service.get_plain_secret(db, row))


def _login(client, email):
    response = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": "Strong123!",
    })
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_setup_encrypts_secret_at_rest_and_keeps_setup_uri_usable(client):
    db = SessionLocal()
    try:
        user = _staff_user(db, "2fa-encrypted-at-rest@clinic.app")
        row, uri, _backup_codes = totp_service.setup(db, user)
        assert row.pending_secret.startswith("fernet:v1:")
        assert len(row.pending_secret) > 64
        assert "secret=" in uri
        plaintext = totp_service.get_plain_secret(db, row)
        assert plaintext not in row.pending_secret
        assert _totp(db, row).verify(_totp(db, row).now())
    finally:
        db.close()


def test_legacy_plaintext_secret_is_encrypted_on_first_successful_use(client):
    db = SessionLocal()
    try:
        user = _staff_user(db, "2fa-legacy-encryption@clinic.app")
        legacy_secret = pyotp.random_base32()
        row = TwoFactorSecret(
            user_id=user.id,
            secret=legacy_secret,
            enabled=True,
            backup_codes=json.dumps([]),
        )
        user.two_factor_enabled = True
        db.add(row)
        db.commit()
        code = pyotp.TOTP(legacy_secret).now()

        assert totp_service.verify_code(db, user, code) is True
        db.commit()  # The login handler commits the surrounding transaction.
        db.refresh(row)
        assert row.secret.startswith("fernet:v1:")
        assert legacy_secret not in row.secret
        assert totp_service.get_plain_secret(db, row) == legacy_secret
    finally:
        db.close()


def test_setup_does_not_rotate_enabled_secret_without_current_totp(client):
    db = SessionLocal()
    try:
        user = _staff_user(db, "2fa-rotate-protected@clinic.app")
        row, _, _backup_codes = totp_service.setup(db, user)
        assert totp_service.confirm(db, user, _totp(db, row).now())
        assert row.confirmed_at is not None
        original_secret = row.secret

        with pytest.raises(ValueError):
            totp_service.setup(db, user)

        db.refresh(row)
        assert row.secret == original_secret
        assert row.enabled is True
        assert user.two_factor_enabled is True
    finally:
        db.close()


def test_setup_rejects_invalid_current_totp_without_changing_secret(client):
    db = SessionLocal()
    try:
        user = _staff_user(db, "2fa-invalid-rotate@clinic.app")
        row, _, _backup_codes = totp_service.setup(db, user)
        assert totp_service.confirm(db, user, _totp(db, row).now())
        original_secret = row.secret

        with pytest.raises(ValueError):
            totp_service.setup(db, user, "000000")

        db.refresh(row)
        assert row.secret == original_secret
        assert row.enabled is True
    finally:
        db.close()


def test_rotation_keeps_mfa_enforced_until_new_authenticator_is_confirmed(client):
    db = SessionLocal()
    try:
        user = _staff_user(db, "2fa-valid-rotate@clinic.app")
        row, _, backup_codes = totp_service.setup(db, user)
        original_secret = totp_service.get_plain_secret(db, row)
        assert totp_service.confirm(db, user, pyotp.TOTP(original_secret).now())

        old_ciphertext = row.secret
        old_backup_hashes = row.backup_codes
        old_totp = pyotp.TOTP(original_secret)
        fresh_step = int(time.time() // old_totp.interval) + 1
        old_code = old_totp.at(fresh_step * old_totp.interval)
        row, _, _new_backup_codes = totp_service.setup(db, user, old_code)

        pending_secret = totp_service.get_plain_secret(db, row)
        assert pending_secret != original_secret
        assert row.secret == old_ciphertext
        assert row.pending_secret.startswith("fernet:v1:")
        assert row.backup_codes == old_backup_hashes
        assert row.enabled is True
        assert row.confirmed_at is not None
        assert user.two_factor_enabled is True
        assert totp_service.is_enabled(db, user) is True
        # Rotation consumes the current old-factor step; existing recovery
        # codes remain usable until the replacement factor is confirmed.
        assert totp_service.verify_code(db, user, backup_codes[0]) is True

        assert totp_service.confirm(db, user, pyotp.TOTP(pending_secret).now())
        db.refresh(row)
        assert row.pending_secret is None
        assert row.secret != old_ciphertext
        pending_totp = pyotp.TOTP(pending_secret)
        next_step = int(time.time() // pending_totp.interval) + 1
        assert totp_service.verify_code(
            db, user, pending_totp.at(next_step * pending_totp.interval)
        ) is True
    finally:
        db.close()


def test_reading_qr_setup_does_not_rotate_secret(client):
    db = SessionLocal()
    try:
        user = _staff_user(db, "2fa-qr-readonly@clinic.app")
        row, _, _backup_codes = totp_service.setup(db, user)
        original_secret = row.pending_secret

        fetched, uri = totp_service.get_setup(db, user)

        assert fetched.id == row.id
        assert uri
        assert fetched.pending_secret == original_secret
    finally:
        db.close()


def test_setup_returns_plain_recovery_codes_but_persists_only_hashes(client):
    db = SessionLocal()
    try:
        user = _staff_user(db, "2fa-backup-codes@clinic.app")
        row, uri, backup_codes = totp_service.setup(db, user)

        assert uri
        assert len(backup_codes) == 8
        assert len(set(backup_codes)) == 8
        pending_stored = json.loads(row.pending_backup_codes)
        assert len(pending_stored) == 8
        assert all(bcrypt.verify(code, hashed) for code, hashed in zip(backup_codes, pending_stored))
        assert all(code not in pending_stored for code in backup_codes)

        assert totp_service.confirm(db, user, _totp(db, row).now())
        stored = json.loads(row.backup_codes)
        assert len(stored) == 8
        assert totp_service.verify_code(db, user, backup_codes[0]) is True
        db.refresh(row)
        assert len(json.loads(row.backup_codes)) == 7
        assert totp_service.verify_code(db, user, backup_codes[0]) is False
    finally:
        db.close()


def test_verify_code_fails_closed_when_enabled_factor_is_missing(client):
    db = SessionLocal()
    try:
        user = _staff_user(db, "2fa-missing-factor@clinic.app")
        user.two_factor_enabled = True
        db.commit()
        assert totp_service.verify_code(db, user, "123456") is False
    finally:
        db.close()


def test_patient_cannot_use_two_factor_endpoints(client):
    email = "2fa-patient-endpoints@clinic.app"
    db = SessionLocal()
    try:
        patient = User(
            email=email,
            hashed_password=hash_password("Strong123!"),
            full_name="Patient MFA",
            role="patient",
            is_active=True,
        )
        db.add(patient)
        db.commit()
    finally:
        db.close()

    headers = _login(client, email)
    assert client.post("/api/v1/auth/2fa/setup", headers=headers, json={}).status_code == 403
    assert client.get("/api/v1/auth/2fa/qr", headers=headers).status_code == 403
    assert client.post("/api/v1/auth/2fa/confirm", headers=headers, json={"code": "123456"}).status_code == 403
    assert client.post("/api/v1/auth/2fa/disable", headers=headers, json={"code": "123456"}).status_code == 403


def test_two_factor_endpoint_rejects_malformed_codes(client):
    email = "2fa-code-validation@clinic.app"
    db = SessionLocal()
    try:
        user = _staff_user(db, email)
        totp_service.setup(db, user)
    finally:
        db.close()

    headers = _login(client, email)
    response = client.post(
        "/api/v1/auth/2fa/confirm",
        headers=headers,
        json={"code": "not-a-code"},
    )
    assert response.status_code == 422

    response = client.post(
        "/api/v1/auth/2fa/setup",
        headers=headers,
        json={"code": "not-a-code"},
    )
    assert response.status_code == 422


def test_login_accepts_totp_and_consumes_recovery_code_once(client):
    email = "2fa-login-flow@clinic.app"
    db = SessionLocal()
    try:
        user = _staff_user(db, email)
        row, _, backup_codes = totp_service.setup(db, user)
        secret = totp_service.get_plain_secret(db, row)
        assert totp_service.confirm(db, user, pyotp.TOTP(secret).now())
    finally:
        db.close()

    no_code = client.post("/api/v1/auth/login", json={
        "email": email, "password": "Strong123!",
    })
    assert no_code.status_code == 401
    assert no_code.json()["detail"] == "TOTP code required"

    totp = pyotp.TOTP(secret)
    fresh_step = int(time.time() // totp.interval) + 1
    valid_totp = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": "Strong123!",
        "totp_code": totp.at(fresh_step * totp.interval),
    })
    assert valid_totp.status_code == 200, valid_totp.text

    recovery_login = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": "Strong123!",
        "totp_code": backup_codes[0],
    })
    assert recovery_login.status_code == 200, recovery_login.text

    reused_recovery = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": "Strong123!",
        "totp_code": backup_codes[0],
    })
    assert reused_recovery.status_code == 401
