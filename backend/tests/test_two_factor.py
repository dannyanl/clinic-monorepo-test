import json

import pyotp
import pytest
from passlib.hash import bcrypt

from app.models import TwoFactorSecret, User
from app.services import totp_service
from app.database.database import SessionLocal


def _staff_user(db, email):
    user = User(
        email=email,
        hashed_password="not-used",
        full_name="2FA Test User",
        role="admin",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_setup_does_not_rotate_enabled_secret_without_current_totp(client):
    db = SessionLocal()
    try:
        user = _staff_user(db, "2fa-rotate-protected@clinic.app")
        row, _, _backup_codes = totp_service.setup(db, user)
        assert totp_service.confirm(db, user, pyotp.TOTP(row.secret).now())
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
        assert totp_service.confirm(db, user, pyotp.TOTP(row.secret).now())
        original_secret = row.secret

        with pytest.raises(ValueError):
            totp_service.setup(db, user, "000000")

        db.refresh(row)
        assert row.secret == original_secret
        assert row.enabled is True
    finally:
        db.close()


def test_setup_rotates_only_after_valid_current_totp_and_requires_reconfirmation(client):
    db = SessionLocal()
    try:
        user = _staff_user(db, "2fa-valid-rotate@clinic.app")
        row, _, _backup_codes = totp_service.setup(db, user)
        assert totp_service.confirm(db, user, pyotp.TOTP(row.secret).now())
        original_secret = row.secret

        row, _, _backup_codes = totp_service.setup(db, user, pyotp.TOTP(original_secret).now())

        assert row.secret != original_secret
        assert row.enabled is False
        assert user.two_factor_enabled is False
    finally:
        db.close()


def test_reading_qr_setup_does_not_rotate_secret(client):
    db = SessionLocal()
    try:
        user = _staff_user(db, "2fa-qr-readonly@clinic.app")
        row, _, _backup_codes = totp_service.setup(db, user)
        original_secret = row.secret

        fetched, uri = totp_service.get_setup(db, user)

        assert fetched.id == row.id
        assert uri
        assert fetched.secret == original_secret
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
        stored = json.loads(row.backup_codes)
        assert len(stored) == 8
        assert all(bcrypt.verify(code, hashed) for code, hashed in zip(backup_codes, stored))
        assert all(code not in stored for code in backup_codes)

        assert totp_service.confirm(db, user, pyotp.TOTP(row.secret).now())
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
