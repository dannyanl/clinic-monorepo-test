"""PostgreSQL-only integration tests for TOTP locking and migrations.

These tests intentionally run against PostgreSQL because SQLite does not
implement SELECT ... FOR UPDATE row-level locking.
"""
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pyotp
import pytest
from sqlalchemy import inspect, text
from passlib.hash import bcrypt

from app.database.database import SessionLocal
from app.models import TwoFactorSecret, User
from app.core.security import hash_password
from app.services import totp_service


pytestmark = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL", "").startswith("postgresql"),
    reason="Requires PostgreSQL row-level locking",
)


def _create_enabled_factor():
    email = f"2fa-pg-{uuid4().hex}@clinic.app"
    db = SessionLocal()
    try:
        user = User(
            email=email,
            hashed_password=hash_password("Strong123!"),
            full_name="PostgreSQL MFA Test",
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        row, _uri, backup_codes = totp_service.setup(db, user)
        secret = totp_service.get_plain_secret(db, row)
        assert totp_service.confirm(db, user, pyotp.TOTP(secret).now())
        return user.id, backup_codes[0]
    finally:
        db.close()


def test_postgres_migrations_reached_pending_totp_rotation_head():
    db = SessionLocal()
    try:
        revision = db.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
        assert revision == "0012_totp_pending_rotation"

        columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("two_factor_secrets")
        }
        assert {"secret", "pending_secret", "backup_codes", "pending_backup_codes"} <= columns
    finally:
        db.close()


def test_recovery_code_can_only_be_consumed_once_under_concurrency():
    user_id, recovery_code = _create_enabled_factor()
    barrier = threading.Barrier(2)

    def consume_code():
        db = SessionLocal()
        try:
            user = db.get(User, user_id)
            assert user is not None
            # Ensure both transactions are ready before either attempts the
            # SELECT FOR UPDATE in verify_code().
            barrier.wait(timeout=15)
            return totp_service.verify_code(db, user, recovery_code)
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(consume_code) for _ in range(2)]
        results = [future.result(timeout=30) for future in futures]

    assert sorted(results) == [False, True]

    db = SessionLocal()
    try:
        row = db.query(TwoFactorSecret).filter(
            TwoFactorSecret.user_id == user_id
        ).one()
        import json
        remaining = json.loads(row.backup_codes or "[]")
        assert len(remaining) == 7
        assert all(not bcrypt.verify(recovery_code, hashed) for hashed in remaining)
    finally:
        db.close()
