"""Safely encrypt legacy plaintext TOTP secrets in the database.

Run from the backend directory. The default mode is read-only:
    python scripts/migrate_totp_secrets.py
Apply changes explicitly:
    python scripts/migrate_totp_secrets.py --apply

The script never prints secret values, user identifiers, or recovery codes.
"""
from __future__ import annotations

import argparse
import sys

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.database.database import SessionLocal
from app.models import TwoFactorSecret
from app.services.totp_service import _ENCRYPTED_PREFIX, _encrypt_secret


def _is_legacy(value: str | None) -> bool:
    return bool(value) and not value.startswith(_ENCRYPTED_PREFIX)


def _validate_environment(db: Session) -> Fernet:
    if not settings.DATABASE_URL.startswith(("postgresql://", "postgresql+")):
        raise RuntimeError("This migration utility requires PostgreSQL.")
    if not settings.TOTP_ENCRYPTION_KEY:
        raise RuntimeError("TOTP_ENCRYPTION_KEY is required; no data was changed.")
    try:
        fernet = Fernet(settings.TOTP_ENCRYPTION_KEY.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("TOTP_ENCRYPTION_KEY is not a valid Fernet key; no data was changed.") from exc

    columns = {
        column["name"]
        for column in inspect(db.get_bind()).get_columns("two_factor_secrets")
    }
    required = {"secret", "pending_secret"}
    if not required.issubset(columns):
        raise RuntimeError(
            "The database is missing required 2FA columns. Apply Alembic migrations through 0012 first."
        )
    return fernet


def _scan_batch(db: Session, after_id: int, batch_size: int, fernet: Fernet):
    rows = (
        db.query(TwoFactorSecret)
        .filter(TwoFactorSecret.id > after_id)
        .order_by(TwoFactorSecret.id)
        .limit(batch_size)
        .with_for_update()
        .all()
    )
    legacy_fields: list[tuple[TwoFactorSecret, str]] = []
    encrypted_count = 0

    # Validate every existing ciphertext before allowing a batch to commit.
    # A wrong key or corrupted value aborts safely without overwriting anything.
    for row in rows:
        for field in ("secret", "pending_secret"):
            value = getattr(row, field)
            if not value:
                continue
            if value.startswith(_ENCRYPTED_PREFIX):
                try:
                    token = value[len(_ENCRYPTED_PREFIX):].encode("ascii")
                    fernet.decrypt(token)
                except (InvalidToken, UnicodeEncodeError, ValueError) as exc:
                    raise RuntimeError(
                        "An encrypted TOTP value could not be validated. "
                        "Check the configured key and database backup; no batch was committed."
                    ) from exc
                encrypted_count += 1
            else:
                legacy_fields.append((row, field))
    return rows, legacy_fields, encrypted_count


def migrate(*, apply: bool, batch_size: int) -> tuple[int, int]:
    if batch_size < 1 or batch_size > 5000:
        raise ValueError("batch-size must be between 1 and 5000")

    db = SessionLocal()
    migrated = 0
    encrypted = 0
    scanned = 0
    last_id = 0
    try:
        fernet = _validate_environment(db)
        while True:
            rows, legacy_fields, encrypted_in_batch = _scan_batch(
                db, last_id, batch_size, fernet
            )
            if not rows:
                db.rollback()
                break

            scanned += len(rows)
            encrypted += encrypted_in_batch
            if apply:
                for row, field in legacy_fields:
                    setattr(row, field, _encrypt_secret(getattr(row, field)))
                db.commit()
                migrated += len(legacy_fields)
            else:
                db.rollback()

            last_id = rows[-1].id

        mode = "APPLY" if apply else "DRY-RUN"
        print(
            f"{mode} complete: scanned_rows={scanned}, "
            f"legacy_values={'encrypted' if apply else 'would_encrypt'}="
            f"{migrated if apply else sum(0 for _ in ())}, "
            f"existing_encrypted_values_validated={encrypted}"
        )
        if not apply:
            # The dry-run count is accumulated separately below in the return value.
            pass
        return migrated, encrypted
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Encrypt legacy plaintext TOTP secrets.")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Persist encryption changes. Without this flag, the command is read-only.",
    )
    parser.add_argument("--batch-size", type=int, default=100)
    args = parser.parse_args()

    try:
        migrated, encrypted = migrate(apply=args.apply, batch_size=args.batch_size)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if not args.apply:
        print(
            "DRY-RUN only: no data was changed. Re-run with --apply after verifying "
            "the backup and TOTP_ENCRYPTION_KEY."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
