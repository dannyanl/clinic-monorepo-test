import pytest

from app.config import settings as settings_module
from app.config.settings import settings
from app.core.logging import redact_sensitive_fields
from app.core.startup_checks import run_startup_checks


def _production_settings(monkeypatch):
    values = {
        "ENVIRONMENT": "production",
        "SECRET_KEY": "a" * 48,
        "SIGNED_LINK_SECRET": "b" * 48,
        "FIRST_ADMIN_PASSWORD": "FirstAdmin-Unique-Password-2026",
        "SUPERADMIN_PASSWORD": "SuperAdmin-Unique-Password-2026",
        "ALGORITHM": "HS256",
        "TOTP_ENCRYPTION_KEY": "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
        "REDIS_URL": "rediss://redis.example:6379/0",
        "BACKEND_CORS_ORIGINS": ["https://app.example.com"],
        "PUBLIC_FRONTEND_URL": "https://app.example.com",
        "SMTP_HOST": "smtp.example.com",
        "SENTRY_DSN": "https://public@example.ingest.sentry.io/1",
    }
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)


def test_production_startup_accepts_explicit_secure_configuration(monkeypatch):
    _production_settings(monkeypatch)
    run_startup_checks()


@pytest.mark.parametrize(
    ("setting", "value", "message"),
    [
        ("REDIS_URL", None, "shared Redis"),
        ("BACKEND_CORS_ORIGINS", ["*"], "wildcard CORS"),
        ("BACKEND_CORS_ORIGINS", ["http://app.example.com"], "HTTPS origin"),
        ("PUBLIC_FRONTEND_URL", "http://app.example.com", "HTTPS origin"),
        ("SIGNED_LINK_SECRET", "a" * 48, "different from SECRET_KEY"),
        ("ALGORITHM", "none", "must be HS256"),
    ],
)
def test_production_startup_rejects_unsafe_configuration(monkeypatch, setting, value, message):
    _production_settings(monkeypatch)
    monkeypatch.setattr(settings, setting, value)

    with pytest.raises(SystemExit, match="STARTUP ABORTED"):
        run_startup_checks()


def test_log_processor_redacts_nested_credentials_and_phi():
    event = {
        "event": "request_completed",
        "access_token": "secret-token",
        "patient_id": 123,
        "metadata": {
            "email": "patient@example.com",
            "password": "do-not-log",
            "status_code": 403,
        },
        "safe_count": 2,
    }

    redacted = redact_sensitive_fields(None, None, event)

    assert redacted["access_token"] == "[REDACTED]"
    assert redacted["patient_id"] == "[REDACTED]"
    assert redacted["metadata"]["email"] == "[REDACTED]"
    assert redacted["metadata"]["password"] == "[REDACTED]"
    assert redacted["metadata"]["status_code"] == 403
    assert redacted["safe_count"] == 2


def test_security_headers_and_cors_are_enforced(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "BACKEND_CORS_ORIGINS", ["https://app.example.com"])

    response = client.get("/health")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["strict-transport-security"].startswith("max-age=")
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]

    allowed = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://app.example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "https://app.example.com"

    denied = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://attacker.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in denied.headers
