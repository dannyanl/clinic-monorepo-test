from app.config.settings import settings
from app.core.startup_checks import run_startup_checks

def test_liveness_probe_does_not_require_database_or_redis(client):
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}

def test_readiness_probe_reports_database_and_optional_redis_in_nonproduction(client, monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "_check_database", lambda: True)
    monkeypatch.setattr(main, "_check_redis", lambda: False)
    monkeypatch.setattr(main, "_is_prod", False)
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert response.json()["database"] is True
    assert response.json()["redis"] is False
    assert response.json()["redis_required"] is False

def test_readiness_probe_fails_closed_when_production_redis_is_unavailable(client, monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "_check_database", lambda: True)
    monkeypatch.setattr(main, "_check_redis", lambda: False)
    monkeypatch.setattr(main, "_is_prod", True)
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
    assert response.json()["redis_required"] is True

def test_startup_rejects_invalid_database_pool_configuration(monkeypatch):
    import pytest
    secure = {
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
        "DB_POOL_SIZE": 0,
    }
    for key, value in secure.items():
        monkeypatch.setattr(settings, key, value)
    with pytest.raises(SystemExit, match="STARTUP ABORTED"):
        run_startup_checks()

def test_readiness_probe_fails_when_database_is_unavailable(client, monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "_check_database", lambda: False)
    monkeypatch.setattr(main, "_check_redis", lambda: True)
    monkeypatch.setattr(main, "_is_prod", False)
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
    assert response.json()["database"] is False

def test_weak_secret_detection_rejects_repeated_and_low_complexity_values():
    from app.core.startup_checks import _is_weak_secret
    assert _is_weak_secret("a" * 48)
    assert _is_weak_secret("x" * 48)
    assert _is_weak_secret("a" * 31)
    assert not _is_weak_secret("A7!random-Secret_2026-unique-value")


def test_production_startup_rejects_shared_bootstrap_password(monkeypatch):
    import pytest
    secure = {
        "ENVIRONMENT": "production",
        "SECRET_KEY": "TestKey-2026-" + "aB3x" * 10,
        "SIGNED_LINK_SECRET": "LinkKey-2026-" + "cD4y" * 10,
        "FIRST_ADMIN_PASSWORD": "Shared-Admin-Password-2026",
        "SUPERADMIN_PASSWORD": "Shared-Admin-Password-2026",
        "ALGORITHM": "HS256",
        "TOTP_ENCRYPTION_KEY": "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
        "REDIS_URL": "rediss://redis.example:6379/0",
        "BACKEND_CORS_ORIGINS": ["https://app.example.com"],
        "PUBLIC_FRONTEND_URL": "https://app.example.com",
        "DB_POOL_SIZE": 10,
    }
    for key, value in secure.items():
        monkeypatch.setattr(settings, key, value)
    with pytest.raises(SystemExit, match="STARTUP ABORTED"):
        run_startup_checks()
