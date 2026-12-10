import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from jose import jwt
from passlib.context import CryptContext

from app.config.settings import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
_BCRYPT_MAX_BYTES = 72


def _normalize_password_for_bcrypt(password: str) -> str:
    password_bytes = password.encode("utf-8")
    if len(password_bytes) <= _BCRYPT_MAX_BYTES:
        return password

    truncated_bytes = password_bytes[:_BCRYPT_MAX_BYTES]
    return truncated_bytes.decode("utf-8", errors="ignore")


def hash_password(password: str) -> str:
    normalized_password = _normalize_password_for_bcrypt(password)
    return pwd_context.hash(normalized_password)


def verify_password(plain: str, hashed: str) -> bool:
    normalized_plain = _normalize_password_for_bcrypt(plain)
    return pwd_context.verify(normalized_plain, hashed)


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
                        token_version: int = 0) -> str:
    return _create_token(
        subject,
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        "access",
        {"role": role, "tid": tenant_id, "tv": token_version},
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


def new_jti() -> str:
    return uuid4().hex


def new_random_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)
