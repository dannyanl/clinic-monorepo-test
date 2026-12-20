import pytest

from app.config.settings import settings
from app.core.logging import redact_sensitive_fields
from app.core.startup_checks import run_startup_checks


def _production_settings(monkeypatch):
    values = {
        "ENVIRONMENT": "production",
        "SECRET_KEY": "TestKey-2026-" + "aB3x" * 10,
        "SIGNED_LINK_SECRET": "LinkKey-2026-" + "cD4y" * 10,
        "FIRST_ADMIN_PASSWORD": "FirstAdmin-Unique-Password-2026",
        "SUPERADMIN_PASSWORD": "SuperAdmin-Unique-Password-2026",
        "ALGORITHM": "HS256",
        "TOTP_ENCRYPTION_KEY": "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
        "REDIS_URL": "rediss://redis.example:6379/0",
        "BACKEND_CORS_ORIGINS": ["https://app.example.com"],
        "PUBLIC_FRONTEND_URL": "https://app.example.com",
        "UPLOAD_DIR": "/var/lib/clinix/uploads",
        "UPLOAD_STORAGE_DURABLE": True,
        "SALES_DEMO_MODE": False,
        "S3_ENDPOINT": "https://s3.us-east-005.backblazeb2.com",
        "S3_BUCKET_NAME": "clinix-test-private",
        "S3_REGION": "us-east-005",
        "S3_ACCESS_KEY_ID": "test-access-key-id",
        "S3_SECRET_ACCESS_KEY": "test-secret-access-key",
        "MAX_UPLOAD_MB": 15,
        "SMTP_HOST": "smtp.example.com",
        "SENTRY_DSN": "https://public@example.ingest.sentry.io/1",
    }
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)


def test_production_startup_accepts_explicit_secure_configuration(monkeypatch):
    from app.services import storage_service

    _production_settings(monkeypatch)
    monkeypatch.setattr(storage_service, "check_s3_bucket", lambda: True)
    run_startup_checks()


@pytest.mark.parametrize(
    ("setting", "value", "message"),
    [
        ("REDIS_URL", None, "shared Redis"),
        ("REDIS_URL", "redis://", "shared Redis"),
        ("BACKEND_CORS_ORIGINS", ["*"], "wildcard CORS"),
        ("BACKEND_CORS_ORIGINS", ["http://app.example.com"], "HTTPS origin"),
        ("PUBLIC_FRONTEND_URL", "http://app.example.com", "HTTPS origin"),
        ("SIGNED_LINK_SECRET", "TestKey-2026-" + "aB3x" * 10, "different from SECRET_KEY"),
        ("ALGORITHM", "none", "must be HS256"),
        ("UPLOAD_STORAGE_DURABLE", False, "UPLOAD_STORAGE_DURABLE"),
        ("UPLOAD_DIR", "./uploads", "UPLOAD_DIR must be an absolute path"),
        ("MAX_UPLOAD_MB", 0, "MAX_UPLOAD_MB"),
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


def test_log_processor_redacts_credentials_and_identifiers_inside_text():
    event = {
        "event": "request_failed",
        "detail": (
            "Login failed for jane.patient@example.com; "
            "Authorization: Bearer abc.def-123; token=reset-secret-value"
        ),
        "url": "https://clinic.example/reset?email=jane.patient@example.com&token=opaque-value",
    }

    redacted = redact_sensitive_fields(None, None, event)
    serialized = str(redacted)

    assert "jane.patient@example.com" not in serialized
    assert "abc.def-123" not in serialized
    assert "reset-secret-value" not in serialized
    assert "opaque-value" not in serialized
    assert "[REDACTED_EMAIL]" in serialized
    assert "Bearer [REDACTED]" in serialized


def test_security_headers_and_cors_are_enforced(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")

    response = client.get("/health")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["strict-transport-security"].startswith("max-age=")
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]

    allowed = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost"

    denied = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://attacker.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in denied.headers
