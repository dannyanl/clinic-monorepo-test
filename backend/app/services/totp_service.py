import json
import secrets

import pyotp
from passlib.hash import bcrypt
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.core.security import now_utc
from app.models import TwoFactorSecret, User


def is_enabled(db: Session, user: User) -> bool:
    """Treat the persisted factor as authoritative even if the user flag is stale."""
    return db.query(TwoFactorSecret.id).filter(
        TwoFactorSecret.user_id == user.id,
        TwoFactorSecret.enabled.is_(True),
    ).first() is not None


def get_setup(db: Session, user: User) -> tuple[TwoFactorSecret | None, str | None]:
    """Read an existing pending setup without rotating its secret."""
    row = db.query(TwoFactorSecret).filter(TwoFactorSecret.user_id == user.id).first()
    if not row:
        return None, None
    uri = pyotp.TOTP(row.secret).provisioning_uri(
        name=user.email, issuer_name=settings.TWO_FA_ISSUER
    )
    return row, uri


def verify_totp_code(db: Session, user: User, code: str) -> bool:
    row = db.query(TwoFactorSecret).filter(
        TwoFactorSecret.user_id == user.id,
        TwoFactorSecret.enabled.is_(True),
    ).first()
    return bool(row and pyotp.TOTP(row.secret).verify(code, valid_window=1))


def issue_plain_backup_codes() -> list[str]:
    """Generate recovery codes; callers must show them only once."""
    return [secrets.token_hex(4) for _ in range(8)]


def setup(
    db: Session, user: User, current_code: str | None = None
) -> tuple[TwoFactorSecret, str, list[str]]:
    row = db.query(TwoFactorSecret).filter(TwoFactorSecret.user_id == user.id).first()
    was_enabled = bool(row and row.enabled)
    if was_enabled:
        if not current_code or not verify_totp_code(db, user, current_code):
            raise ValueError("Current authenticator code is required to rotate 2FA")

    secret = pyotp.random_base32()
    backup_codes = issue_plain_backup_codes()
    hashed = [bcrypt.hash(code) for code in backup_codes]
    if row:
        row.secret = secret
        # Keep the factor enabled while rotating an already-enabled authenticator.
        # This prevents a password-only login window before the new factor is confirmed.
        row.enabled = was_enabled
        row.backup_codes = json.dumps(hashed)
        row.confirmed_at = None
    else:
        row = TwoFactorSecret(
            user_id=user.id, secret=secret, enabled=False,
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
    if not row:
        return False
    if not pyotp.TOTP(row.secret).verify(code, valid_window=1):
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
    # Fail closed if the enabled factor is missing; stale user flags must not bypass MFA.
    if not row:
        return False
    if pyotp.TOTP(row.secret).verify(code, valid_window=1):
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
