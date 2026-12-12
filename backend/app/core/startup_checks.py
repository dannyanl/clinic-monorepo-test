"""Startup safety checks — fails fast on insecure defaults in production."""
import re
import sys

from cryptography.fernet import Fernet

from app.config.settings import settings
from app.core.logging import log

_INSECURE_SECRETS = {
    "change-me", "change-me-signed", "secret", "changeme", "",
    "clinix-dev-secret-key-change-in-production-please-use-random-string",
    "clinix-dev-signed-link-secret-different-from-secret-key-value",
}
_INSECURE_PASSWORDS = {"Admin1234!", "SuperAdmin1234!", "admin1234", "password", "123456", "CHANGE_ME_WITH_A_STRONG_PASSWORD", ""}
_VALID_ENVIRONMENTS = {"development", "staging", "production", "prod", "test"}


def _is_weak_secret(value: str) -> bool:
    if len(value) < 32:
        return True
    if re.match(r"^[a-z\-]+$", value):
        return True
    if re.match(r"^(.)\1+$", value):
        return True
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

        if settings.FIRST_ADMIN_PASSWORD in _INSECURE_PASSWORDS or len(settings.FIRST_ADMIN_PASSWORD) < 12:
            errors.append(
                "FIRST_ADMIN_PASSWORD is set to a weak/default value. "
                "Use a unique password with at least 12 characters."
            )

        if settings.SUPERADMIN_PASSWORD in _INSECURE_PASSWORDS or len(settings.SUPERADMIN_PASSWORD) < 12:
            errors.append(
                "SUPERADMIN_PASSWORD is set to a weak/default value. "
                "Use a unique password with at least 12 characters."
            )

        if not settings.TOTP_ENCRYPTION_KEY:
            errors.append("TOTP_ENCRYPTION_KEY is required in production to protect authenticator secrets.")
        else:
            try:
                Fernet(settings.TOTP_ENCRYPTION_KEY.encode("ascii"))
            except (ValueError, UnicodeEncodeError):
                errors.append("TOTP_ENCRYPTION_KEY is invalid; provide a valid Fernet key.")

        if not settings.SMTP_HOST:
            log.warning("startup_check_warn", msg="SMTP_HOST not configured — email notifications disabled.")

        if not settings.SENTRY_DSN:
            log.warning("startup_check_warn", msg="SENTRY_DSN not configured — error tracking disabled.")

        if not settings.REDIS_URL:
            log.warning("startup_check_warn", msg="REDIS_URL not configured — rate limits use per-process memory storage.")

        if "localhost" in settings.PUBLIC_FRONTEND_URL:
            errors.append("PUBLIC_FRONTEND_URL still points to localhost. Set the real production URL.")

        if errors:
            for e in errors:
                log.error("startup_check_failed", error=e)
            sys.exit(
                f"STARTUP ABORTED — {len(errors)} security check(s) failed. "
                "Fix the issues above before running in production."
            )

    log.info("startup_checks_passed", env=env)
