import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from jose import jwt
from passlib.context import CryptContext

from app.config.settings import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
_BCRYPT_MAX_BYTES = 72
_BCRYPT_SHA256_PREFIX = "bcrypt-sha256$"


def _password_digest(password: str) -> str:
    """Pre-hash UTF-8 passwords so bcrypt never truncates meaningful input."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    # SHA-256 hex is 64 ASCII bytes, safely below bcrypt's 72-byte limit.
    return _BCRYPT_SHA256_PREFIX + pwd_context.hash(_password_digest(password))


def verify_password(plain: str, hashed: str) -> bool:
    if hashed.startswith(_BCRYPT_SHA256_PREFIX):
        bcrypt_hash = hashed[len(_BCRYPT_SHA256_PREFIX):]
        return pwd_context.verify(_password_digest(plain), bcrypt_hash)

    # Backward compatibility for existing raw-bcrypt hashes. Never truncate a
    # candidate: a >72-byte input could otherwise authenticate as its prefix.
    if len(plain.encode("utf-8")) > _BCRYPT_MAX_BYTES:
        return False
    return pwd_context.verify(plain, hashed)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    """Normalize a possibly-naive datetime to UTC-aware."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _create_token(subject: str | int, expires_delta: timedelta, token_type: str,
                  extra: dict[str, Any] | None = None) -> str:
    expire = now_utc() + expires_delta
    payload: dict[str, Any] = {"sub": str(subject), "exp": expire, "type": token_type}
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_access_token(subject: str | int, role: str,
                        tenant_id: int | None = None,
                        token_version: int = 0,
                        tenant_slug: str | None = None) -> str:
    return _create_token(
        subject,
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        "access",
        {"role": role, "tid": tenant_id, "tv": token_version, "ts": tenant_slug},
    )


def create_refresh_token(subject: str | int, jti: str,
                         token_version: int = 0) -> tuple[str, datetime]:
    expires_at = now_utc() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    token = jwt.encode(
        {"sub": str(subject), "exp": expires_at, "type": "refresh",
         "jti": jti, "tv": token_version},
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    return token, expires_at


def decode_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


def hash_opaque_token(token: str) -> str:
    """Store only a one-way digest of emailed verification/reset tokens."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_jti() -> str:
    return uuid4().hex


def new_random_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)
