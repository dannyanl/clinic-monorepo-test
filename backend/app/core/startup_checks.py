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
    normalized = value.replace("-", "")
    if normalized.isalpha() and normalized.islower():
        return True
    if re.match(r"^(.)\1+$", value):
        return True
    return False


def _is_https_origin(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        return (
            parsed.scheme == "https" and bool(parsed.netloc)
            and not parsed.username and not parsed.password
            and parsed.path in ("", "/") and not parsed.query and not parsed.fragment
        )
    except ValueError:
        return False


def _has_valid_redis_endpoint(value: str | None) -> bool:
    if not value:
        return False
    try:
        parsed = urlsplit(value)
        return (
            parsed.scheme in ("redis", "rediss")
            and bool(parsed.hostname)
            and parsed.hostname.lower() not in {"localhost", "127.0.0.1", "::1"}
            and parsed.port != 0
        )
    except ValueError:
        return False


def run_startup_checks() -> None:
    env = (settings.ENVIRONMENT or "").strip().lower()
    if env not in _VALID_ENVIRONMENTS:
        log.warning("startup_check_warn", msg=f"Unknown ENVIRONMENT '{env}'.")

    if env in ("production", "staging", "prod"):
        errors: list[str] = []
        if settings.SECRET_KEY in _INSECURE_SECRETS or _is_weak_secret(settings.SECRET_KEY):
            errors.append("SECRET_KEY must be a strong random value (>=32 chars).")
        if settings.SIGNED_LINK_SECRET in _INSECURE_SECRETS or _is_weak_secret(settings.SIGNED_LINK_SECRET):
            errors.append("SIGNED_LINK_SECRET must be a strong random value (>=32 chars).")
        elif settings.SIGNED_LINK_SECRET == settings.SECRET_KEY:
            errors.append("SIGNED_LINK_SECRET must be different from SECRET_KEY.")
        if settings.FIRST_ADMIN_PASSWORD in _INSECURE_PASSWORDS or len(settings.FIRST_ADMIN_PASSWORD) < 12:
            errors.append("FIRST_ADMIN_PASSWORD must be unique and at least 12 characters.")
        if settings.SUPERADMIN_PASSWORD in _INSECURE_PASSWORDS or len(settings.SUPERADMIN_PASSWORD) < 12:
            errors.append("SUPERADMIN_PASSWORD must be unique and at least 12 characters.")
        if settings.FIRST_ADMIN_PASSWORD == settings.SUPERADMIN_PASSWORD:
            errors.append("FIRST_ADMIN_PASSWORD and SUPERADMIN_PASSWORD must be different.")
        if settings.ALGORITHM != "HS256":
            errors.append("ALGORITHM must be HS256; asymmetric algorithms are not configured.")
        if not settings.TOTP_ENCRYPTION_KEY:
            errors.append("TOTP_ENCRYPTION_KEY is required in production.")
        else:
            try:
                Fernet(settings.TOTP_ENCRYPTION_KEY.encode("ascii"))
            except (ValueError, UnicodeEncodeError):
                errors.append("TOTP_ENCRYPTION_KEY is invalid; provide a valid Fernet key.")
        if not _has_valid_redis_endpoint(settings.REDIS_URL):
            errors.append("REDIS_URL must point to a valid shared, non-loopback Redis endpoint; in-memory and per-container rate limits are unsafe across workers.")
        origins = settings.BACKEND_CORS_ORIGINS or []
        if not origins or "*" in origins:
            errors.append("BACKEND_CORS_ORIGINS must contain explicit origins; wildcard CORS is forbidden.")
        elif any(not _is_https_origin(origin) for origin in origins):
            errors.append("Every BACKEND_CORS_ORIGINS entry must be an HTTPS origin.")
        if not _is_https_origin(settings.PUBLIC_FRONTEND_URL):
            errors.append("PUBLIC_FRONTEND_URL must be an HTTPS origin in production.")
        if settings.DB_POOL_SIZE < 1 or settings.DB_MAX_OVERFLOW < 0:
            errors.append("DB_POOL_SIZE must be >=1 and DB_MAX_OVERFLOW must be >=0.")
        if settings.DB_POOL_TIMEOUT_SECONDS < 1 or settings.DB_POOL_RECYCLE_SECONDS < 1:
            errors.append("Database pool timeout and recycle values must be positive.")
        if settings.HEALTHCHECK_REDIS_TIMEOUT_SECONDS <= 0:
            errors.append("HEALTHCHECK_REDIS_TIMEOUT_SECONDS must be positive.")
        if not 0 <= settings.SENTRY_TRACES_SAMPLE_RATE <= 1:
            errors.append("SENTRY_TRACES_SAMPLE_RATE must be between 0 and 1.")
        s3_values = (
            settings.S3_ENDPOINT, settings.S3_BUCKET_NAME, settings.S3_REGION,
            settings.S3_ACCESS_KEY_ID, settings.S3_SECRET_ACCESS_KEY,
        )
        s3_configured = all(s3_values)
        if any(s3_values) and not s3_configured:
            errors.append("S3 storage configuration is incomplete; provide endpoint, bucket, region, access key ID, and secret access key together.")
        if s3_configured and not _is_https_origin(settings.S3_ENDPOINT):
            errors.append("S3_ENDPOINT must be a valid HTTPS endpoint origin.")
        if settings.UPLOAD_STORAGE_DURABLE and not s3_configured:
            errors.append("UPLOAD_STORAGE_DURABLE cannot be true without complete private S3 storage configuration.")
        if settings.UPLOAD_STORAGE_DURABLE and s3_configured:
            try:
                from app.services.storage_service import check_s3_bucket
                check_s3_bucket()
            except Exception:
                errors.append("Configured private S3 bucket access check failed; verify bucket, endpoint, region, and bucket-scoped key permissions.")
        if not settings.UPLOAD_STORAGE_DURABLE:
            if settings.SALES_DEMO_MODE:
                log.warning("startup_check_warn", msg="Medical-file storage is not restore-certified; keep demo data synthetic until a backup/restore drill passes.")
            else:
                errors.append("UPLOAD_STORAGE_DURABLE must be true outside SALES_DEMO_MODE after private storage and restore testing.")
        if not s3_configured and not settings.SALES_DEMO_MODE:
            errors.append("Private S3 storage is required outside SALES_DEMO_MODE.")
        if settings.MAX_UPLOAD_MB < 1:
            errors.append("MAX_UPLOAD_MB must be at least 1.")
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
