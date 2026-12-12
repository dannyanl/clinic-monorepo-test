import json
import secrets
from datetime import datetime, timezone

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from passlib.hash import bcrypt
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.core.security import now_utc
from app.models import TwoFactorSecret, User


_ENCRYPTED_PREFIX = "fernet:v1:"


def _fernet() -> Fernet:
    key = settings.TOTP_ENCRYPTION_KEY
    if not key:
        raise RuntimeError("TOTP_ENCRYPTION_KEY is required for authenticator operations")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("TOTP_ENCRYPTION_KEY must be a valid Fernet key") from exc


def _encrypt_secret(secret: str) -> str:
    token = _fernet().encrypt(secret.encode("utf-8")).decode("ascii")
    return _ENCRYPTED_PREFIX + token


def _decrypt_value(db: Session, row: TwoFactorSecret, field: str) -> str:
    stored = getattr(row, field)
    if not stored:
        raise RuntimeError("Authenticator secret is missing")
    if stored.startswith(_ENCRYPTED_PREFIX):
        try:
            token = stored[len(_ENCRYPTED_PREFIX):].encode("ascii")
            return _fernet().decrypt(token).decode("utf-8")
        except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError, ValueError) as exc:
            raise RuntimeError("Stored TOTP secret cannot be decrypted") from exc

    # Lazy migration preserves existing authenticators while encrypting legacy
    # plaintext values on their next successful use.
    plaintext = stored
    setattr(row, field, _encrypt_secret(plaintext))
    db.flush()
    return plaintext


def _active_secret(db: Session, row: TwoFactorSecret) -> str:
    return _decrypt_value(db, row, "secret")


def _pending_secret(db: Session, row: TwoFactorSecret) -> str:
    return _decrypt_value(db, row, "pending_secret")


def get_plain_secret(db: Session, row: TwoFactorSecret) -> str:
    """Return pending enrollment secret when present, otherwise active secret."""
    if row.pending_secret:
        return _pending_secret(db, row)
    return _active_secret(db, row)


def is_enabled(db: Session, user: User) -> bool:
    return db.query(TwoFactorSecret.id).filter(
        TwoFactorSecret.user_id == user.id,
        TwoFactorSecret.enabled.is_(True),
    ).first() is not None


def get_setup(db: Session, user: User) -> tuple[TwoFactorSecret | None, str | None]:
    row = db.query(TwoFactorSecret).filter(TwoFactorSecret.user_id == user.id).first()
    if not row:
        return None, None
    # Never expose an already-active authenticator via the QR read endpoint.
    # A pending enrollment can be re-read; an active rotation is a new pending key.
    if row.pending_secret:
        secret = _pending_secret(db, row)
    elif not row.enabled:
        secret = _active_secret(db, row)
    else:
        return row, None
    uri = pyotp.TOTP(secret).provisioning_uri(
        name=user.email, issuer_name=settings.TWO_FA_ISSUER
    )
    db.commit()
    return row, uri


def _matching_totp_step(secret: str, code: str) -> int | None:
    """Return the accepted TOTP counter within the configured clock window."""
    totp = pyotp.TOTP(secret)
    current = totp.timecode(now_utc())
    for step in (current - 1, current, current + 1):
        if secrets.compare_digest(totp.at(step * totp.interval), code):
            return step
    return None


def verify_totp_code(db: Session, user: User, code: str) -> bool:
    return verify_code(db, user, code)


def issue_plain_backup_codes() -> list[str]:
    return [secrets.token_hex(4) for _ in range(8)]


def setup(
    db: Session, user: User, current_code: str | None = None
) -> tuple[TwoFactorSecret, str, list[str]]:
    row = db.query(TwoFactorSecret).filter(
        TwoFactorSecret.user_id == user.id
    ).with_for_update().first()
    was_enabled = bool(row and row.enabled)
    if was_enabled:
        current_step = _matching_totp_step(_active_secret(db, row), current_code or "")
        if current_step is None or (
            row.last_used_step is not None and current_step <= row.last_used_step
        ):
            raise ValueError("A fresh current authenticator code is required to rotate 2FA")
        row.last_used_step = current_step

    secret = pyotp.random_base32()
    backup_codes = issue_plain_backup_codes()
    hashed = [bcrypt.hash(code) for code in backup_codes]
    encrypted_secret = _encrypt_secret(secret)
    if row:
        # Keep active secret and recovery codes intact until the new factor is
        # explicitly confirmed. Abandoned rotation therefore cannot lock users out.
        row.pending_secret = encrypted_secret
        row.pending_backup_codes = json.dumps(hashed)
    else:
        row = TwoFactorSecret(
            user_id=user.id,
            secret="",
            pending_secret=encrypted_secret,
            enabled=False,
            backup_codes=json.dumps([]),
            pending_backup_codes=json.dumps(hashed),
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    uri = pyotp.TOTP(secret).provisioning_uri(
        name=user.email, issuer_name=settings.TWO_FA_ISSUER
    )
    return row, uri, backup_codes


def confirm(db: Session, user: User, code: str, *, commit: bool = True) -> bool:
    row = db.query(TwoFactorSecret).filter(
        TwoFactorSecret.user_id == user.id
    ).with_for_update().first()
    if not row or (row.enabled and not row.pending_secret):
        return False

    field = "pending_secret" if row.pending_secret else "secret"
    secret = _decrypt_value(db, row, field)
    accepted_step = _matching_totp_step(secret, code)
    if accepted_step is None:
        return False
    if field == "secret" and row.last_used_step is not None and accepted_step <= row.last_used_step:
        return False

    if row.pending_secret:
        row.secret = row.pending_secret
        row.pending_secret = None
        if row.pending_backup_codes is not None:
            row.backup_codes = row.pending_backup_codes
        row.pending_backup_codes = None
    row.enabled = True
    row.confirmed_at = now_utc()
    row.last_used_step = accepted_step
    user.two_factor_enabled = True
    if commit:
        db.commit()
    else:
        db.flush()
    return True


def verify_code(db: Session, user: User, code: str) -> bool:
    row = db.query(TwoFactorSecret).filter(
        TwoFactorSecret.user_id == user.id,
        TwoFactorSecret.enabled.is_(True)
    ).with_for_update().first()
    if not row:
        return False
    secret = _active_secret(db, row)
    accepted_step = _matching_totp_step(secret, code)
    if accepted_step is not None:
        if row.last_used_step is not None and accepted_step <= row.last_used_step:
            return False
        row.last_used_step = accepted_step
        db.commit()
        return True
    try:
        codes = json.loads(row.backup_codes or "[]")
    except Exception:
        codes = []
    for i, hashed in enumerate(codes):
        if bcrypt.verify(code, hashed):
            codes.pop(i)
            row.backup_codes = json.dumps(codes)
            db.commit()
            return True
    return False


def disable(db: Session, user: User, *, commit: bool = True) -> None:
    db.query(TwoFactorSecret).filter(TwoFactorSecret.user_id == user.id).delete()
    user.two_factor_enabled = False
    if commit:
        db.commit()
    else:
        db.flush()
