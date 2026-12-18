import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Test-only settings must be set before importing application modules.
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only")
os.environ.setdefault("FIRST_ADMIN_EMAIL", "admin@clinic.app")
os.environ.setdefault("FIRST_ADMIN_PASSWORD", "Admin1234!")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("BACKEND_CORS_ORIGINS", '["http://localhost"]')
# Deterministic test-only Fernet key. Never reuse outside CI/local tests.
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=")

_DATABASE_URL = os.environ.get("DATABASE_URL", "")

if _DATABASE_URL and _DATABASE_URL.startswith("postgresql"):
    os.environ["DATABASE_URL"] = _DATABASE_URL
    _engine = create_engine(_DATABASE_URL, pool_pre_ping=True)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=_engine)
    _USE_SQLITE = False
else:
    _SQLITE_URL = "sqlite:///:memory:"
    os.environ["DATABASE_URL"] = _SQLITE_URL
    _engine = create_engine(
        _SQLITE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=_engine)
    _USE_SQLITE = True

import app.database.database as _db_mod  # noqa: E402
from app import database  # noqa: E402
from app.database.database import Base, get_db  # noqa: E402

_db_mod.engine = _engine
_db_mod.SessionLocal = TestingSession
database.engine = _engine
database.SessionLocal = TestingSession


@pytest.fixture(scope="session")
def app():
    from app.main import app as fastapi_app

    Base.metadata.create_all(bind=_engine)

    from app.utils.bootstrap import ensure_first_admin
    ensure_first_admin()

    yield fastapi_app

    if _USE_SQLITE:
        Base.metadata.drop_all(bind=_engine)


@pytest.fixture(scope="session")
def client(app):
    def _override():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture(scope="session")
def admin_token(client):
    r = client.post(
        "/api/v1/auth/login",
        json={
            "email": os.environ["FIRST_ADMIN_EMAIL"],
            "password": os.environ["FIRST_ADMIN_PASSWORD"],
        },
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]

@pytest.fixture(scope="session")
def receptionist_token(client, admin_token):
    """Create a least-privilege receptionist in the bootstrap clinic."""
    from uuid import uuid4

    email = f"reports-receptionist-{uuid4().hex[:10]}@clinic.app"
    created = client.post(
        "/api/v1/staff",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "email": email,
            "full_name": "Reports Receptionist",
            "password": "Receptionist!123",
            "role": "receptionist",
        },
    )
    assert created.status_code == 201, created.text
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Receptionist!123"},
    )
    assert login.status_code == 200, login.text
    return login.json()["access_token"]


@pytest.fixture
def privacy_reviewer_token(client, admin_token):
    """Create a second clinic administrator for privacy-review workflow tests."""
    from uuid import uuid4
    from app.core.security import hash_password
    from app.models import User

    email = f"privacy-reviewer-{uuid4().hex[:10]}@clinic.app"
    db = TestingSession()
    try:
        owner = db.query(User).filter(User.email == os.environ["FIRST_ADMIN_EMAIL"]).one()
        reviewer = User(
            email=email,
            full_name="Privacy Reviewer",
            hashed_password=hash_password("Reviewer!12345"),
            role="admin",
            tenant_id=owner.tenant_id,
            is_active=True,
            email_verified=True,
        )
        db.add(reviewer)
        db.commit()
    finally:
        db.close()
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Reviewer!12345"},
    )
    assert login.status_code == 200, login.text
    try:
        yield login.json()["access_token"]
    finally:
        # Keep the reviewer row for any audit/FK references, but never leak an
        # extra active administrator into the shared test database.
        cleanup_db = TestingSession()
        try:
            cleanup_reviewer = cleanup_db.query(User).filter(User.email == email).one_or_none()
            if cleanup_reviewer is not None:
                cleanup_reviewer.is_active = False
                cleanup_db.commit()
        finally:
            cleanup_db.close()
