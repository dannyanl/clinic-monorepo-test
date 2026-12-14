#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

: "${BACKUP_FILE:?BACKUP_FILE must point to an encrypted .dump.age backup}"
: "${AGE_IDENTITY_FILE:?AGE_IDENTITY_FILE must point to the private age identity file}"
: "${RESTORE_DATABASE_URL:?RESTORE_DATABASE_URL must point to a dedicated EMPTY restore database}"
: "${RESTORE_CONFIRM:?Set RESTORE_CONFIRM=RESTORE_TO_EMPTY_DATABASE to proceed}"
[[ "$RESTORE_CONFIRM" == "RESTORE_TO_EMPTY_DATABASE" ]] || {
  echo "Refusing restore: explicit confirmation is required." >&2
  exit 1
}
command -v age >/dev/null || { echo "age is required" >&2; exit 1; }
command -v pg_restore >/dev/null || { echo "pg_restore is required" >&2; exit 1; }
command -v psql >/dev/null || { echo "psql is required" >&2; exit 1; }

if [[ -f "$BACKUP_FILE.sha256" ]]; then
  (cd "$(dirname "$BACKUP_FILE")" && sha256sum --check "$(basename "$BACKUP_FILE").sha256")
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT
ARCHIVE="$TMP_DIR/restore.dump"
age --decrypt --identity "$AGE_IDENTITY_FILE" --output "$ARCHIVE" "$BACKUP_FILE"
pg_restore --list "$ARCHIVE" >/dev/null

TABLE_COUNT="$(psql "$RESTORE_DATABASE_URL" -Atqc "SELECT count(*) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog','information_schema')")"
[[ "$TABLE_COUNT" == "0" ]] || {
  echo "Refusing restore: target database is not empty." >&2
  exit 1
}
pg_restore --exit-on-error --no-owner --no-privileges --dbname="$RESTORE_DATABASE_URL" "$ARCHIVE"
echo "Restore completed. Run application smoke tests and verify integrity in the isolated recovery environment."
