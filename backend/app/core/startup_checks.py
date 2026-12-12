"""Startup safety checks — fail closed on insecure production configuration."""
import re
import sys
from urllib.parse import urlsplit

from cryptography.fernet import Fernet

from app.config.settings import settings
from app.core.logging import log

_INSECURE_SECRETS = {
    "change-me", "change-me-signed", "secret", "changeme", "",
    "clinix-dev-secret-key-change-in-production-please-use-random-string",
    "clinix-dev-signed-link-secret-different-from-secret-key-value",
}
_INSECURE_PASSWORDS = {
    "Admin1234!", "SuperAdmin1234!", "admin1234", "password", "123456",
    "CHANGE_ME_WITH_A_STRONG_PASSWORD", "",
}
_VALID_ENVIRONMENTS = {"development", "staging", "production", "prod", "test"}


def _is_weak_secret(value: str) -> bool:
    if len(value) < 32:
        return True
    if re.match(r"^[a-z\\-]+$", value):
        return True
    if re.match(r"^(.)\\1+$", value):
        return True
    return False


def _is_https_origin(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        return parsed.scheme == "https" and bool(parsed.netloc) and not parsed.username and not parsed.password and parsed.path in ("", "/") and not parsed.query and not parsed.fragment
    except ValueError:
        return False


def run_startup_checks() -> None:
    env = (settings.ENVIRONMENT or "").strip().lower()

    if env not in _VALID_ENVIRONMENTS:
        log.warning(
            "startup_check_warn",
            msg=f"Unknown ENVIRONMENT '{env}'. Expected one of: {', '.join(sorted(_VALID_ENVIRONMENTS))}",
        )

    if env in ("production", "staging", "prod"):
        errors: list[str] = []

        if settings.SECRET_KEY in _INSECURE_SECRETS or _is_weak_secret(settings.SECRET_KEY):
            errors.append("SECRET_KEY is set to an insecure default. Set a strong random value (>=32 chars).")

        if settings.SIGNED_LINK_SECRET in _INSECURE_SECRETS or _is_weak_secret(settings.SIGNED_LINK_SECRET):
            errors.append("SIGNED_LINK_SECRET is set to an insecure default. Set a strong random value (>=32 chars).")
        elif settings.SIGNED_LINK_SECRET == settings.SECRET_KEY:
            errors.append("SIGNED_LINK_SECRET must be different from SECRET_KEY.")

        if settings.FIRST_ADMIN_PASSWORD in _INSECURE_PASSWORDS or len(settings.FIRST_ADMIN_PASSWORD) < 12:
            errors.append("FIRST_ADMIN_PASSWORD is set to a weak/default value. Use a unique password with at least 12 characters.")

        if settings.SUPERADMIN_PASSWORD in _INSECURE_PASSWORDS or len(settings.SUPERADMIN_PASSWORD) < 12:
            errors.append("SUPERADMIN_PASSWORD is set to a weak/default value. Use a unique password with at least 12 characters.")

        if settings.ALGORITHM != "HS256":
            errors.append("ALGORITHM must be HS256; asymmetric algorithms are not configured.")

        if not settings.TOTP_ENCRYPTION_KEY:
            errors.append("TOTP_ENCRYPTION_KEY is required in production to protect authenticator secrets.")
        else:
            try:
                Fernet(settings.TOTP_ENCRYPTION_KEY.encode("ascii"))
            except (ValueError, UnicodeEncodeError):
                errors.append("TOTP_ENCRYPTION_KEY is invalid; provide a valid Fernet key.")

        if not settings.REDIS_URL or not settings.REDIS_URL.startswith(("redis://", "rediss://")):
            errors.append("REDIS_URL must point to a shared Redis service in production; in-memory rate limits are not safe across workers.")

        origins = settings.BACKEND_CORS_ORIGINS or []
        if not origins or "*" in origins:
            errors.append("BACKEND_CORS_ORIGINS must contain explicit trusted origins; wildcard CORS is forbidden.")
        elif any(not _is_https_origin(origin) for origin in origins):
            errors.append("Every BACKEND_CORS_ORIGINS entry must be an HTTPS origin without paths, credentials, query, or fragment.")

        if not _is_https_origin(settings.PUBLIC_FRONTEND_URL):
            errors.append("PUBLIC_FRONTEND_URL must be an HTTPS origin in production.")

        if not settings.SMTP_HOST:
            log.warning("startup_check_warn", msg="SMTP_HOST not configured — email notifications disabled.")
        if not settings.SENTRY_DSN:
            log.warning("startup_check_warn", msg="SENTRY_DSN not configured — error tracking disabled.")

        if errors:
            for error in errors:
                log.error("startup_check_failed", error=error)
            sys.exit(
                f"STARTUP ABORTED — {len(errors)} security check(s) failed. "
                "Fix the issues above before running in production."
            )

    log.info("startup_checks_passed", env=env)
