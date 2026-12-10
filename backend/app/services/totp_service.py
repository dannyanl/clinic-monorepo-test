import json
import secrets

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


def _decrypt_secret(db: Session, row: TwoFactorSecret) -> str:
    stored = row.secret
    if stored.startswith(_ENCRYPTED_PREFIX):
        try:
            token = stored[len(_ENCRYPTED_PREFIX):].encode("ascii")
            return _fernet().decrypt(token).decode("utf-8")
        except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError, ValueError) as exc:
            raise RuntimeError("Stored TOTP secret cannot be decrypted") from exc

    # Lazy migration preserves existing authenticators and does not require
    # plaintext secrets to be reset when the encryption key is introduced.
    plaintext = stored
    row.secret = _encrypt_secret(plaintext)
    db.flush()
    return plaintext


def get_plain_secret(db: Session, row: TwoFactorSecret) -> str:
    """Return plaintext only for the one-time setup response and URI builder."""
    return _decrypt_secret(db, row)


def is_enabled(db: Session, user: User) -> bool:
    return db.query(TwoFactorSecret.id).filter(
        TwoFactorSecret.user_id == user.id,
        TwoFactorSecret.enabled.is_(True),
    ).first() is not None


def get_setup(db: Session, user: User) -> tuple[TwoFactorSecret | None, str | None]:
    row = db.query(TwoFactorSecret).filter(TwoFactorSecret.user_id == user.id).first()
    if not row:
        return None, None
    secret = _decrypt_secret(db, row)
    uri = pyotp.TOTP(secret).provisioning_uri(
        name=user.email, issuer_name=settings.TWO_FA_ISSUER
    )
    # Persist a legacy-secret upgrade even though this is a read endpoint.
    db.commit()
    return row, uri


def verify_totp_code(db: Session, user: User, code: str) -> bool:
    row = db.query(TwoFactorSecret).filter(
        TwoFactorSecret.user_id == user.id,
        TwoFactorSecret.enabled.is_(True),
    ).first()
    return bool(row and pyotp.TOTP(_decrypt_secret(db, row)).verify(code, valid_window=1))


def issue_plain_backup_codes() -> list[str]:
    return [secrets.token_hex(4) for _ in range(8)]


def setup(
    db: Session, user: User, current_code: str | None = None
) -> tuple[TwoFactorSecret, str, list[str]]:
    row = db.query(TwoFactorSecret).filter(TwoFactorSecret.user_id == user.id).first()
    was_enabled = bool(row and row.enabled)
    if was_enabled and (not current_code or not verify_totp_code(db, user, current_code)):
        raise ValueError("Current authenticator code is required to rotate 2FA")

    secret = pyotp.random_base32()
    backup_codes = issue_plain_backup_codes()
    hashed = [bcrypt.hash(code) for code in backup_codes]
    encrypted_secret = _encrypt_secret(secret)
    if row:
        row.secret = encrypted_secret
        row.enabled = was_enabled
        row.backup_codes = json.dumps(hashed)
        row.confirmed_at = None
    else:
        row = TwoFactorSecret(
            user_id=user.id, secret=encrypted_secret, enabled=False,
            backup_codes=json.dumps(hashed)
        )
        db.add(row)
    if was_enabled:
        user.two_factor_enabled = True
    db.commit()
    db.refresh(row)
    uri = pyotp.TOTP(secret).provisioning_uri(
        name=user.email, issuer_name=settings.TWO_FA_ISSUER
    )
    return row, uri, backup_codes


def confirm(db: Session, user: User, code: str) -> bool:
    row = db.query(TwoFactorSecret).filter(TwoFactorSecret.user_id == user.id).first()
    if not row or not pyotp.TOTP(_decrypt_secret(db, row)).verify(code, valid_window=1):
        return False
    row.enabled = True
    row.confirmed_at = now_utc()
    user.two_factor_enabled = True
    db.commit()
    return True


def verify_code(db: Session, user: User, code: str) -> bool:
    row = db.query(TwoFactorSecret).filter(
        TwoFactorSecret.user_id == user.id,
        TwoFactorSecret.enabled.is_(True)
    ).with_for_update().first()
    if not row:
        return False
    if pyotp.TOTP(_decrypt_secret(db, row)).verify(code, valid_window=1):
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


def disable(db: Session, user: User) -> None:
    db.query(TwoFactorSecret).filter(TwoFactorSecret.user_id == user.id).delete()
    user.two_factor_enabled = False
    db.commit()
