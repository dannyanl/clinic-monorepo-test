#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

: "${DATABASE_URL:?DATABASE_URL is required}"
: "${BACKUP_AGE_RECIPIENT:?BACKUP_AGE_RECIPIENT is required (age public recipient)}"
command -v pg_dump >/dev/null || { echo "pg_dump is required" >&2; exit 1; }
command -v age >/dev/null || { echo "age is required" >&2; exit 1; }

BACKUP_DIR="${BACKUP_DIR:-./private-backups}"
BACKUP_PREFIX="${BACKUP_PREFIX:-clinic-postgres}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT
ARCHIVE="$TMP_DIR/$BACKUP_PREFIX-$TIMESTAMP.dump"
ENCRYPTED="$BACKUP_DIR/$BACKUP_PREFIX-$TIMESTAMP.dump.age"

pg_dump --format=custom --no-owner --no-acl --file="$ARCHIVE" "$DATABASE_URL"
pg_restore --list "$ARCHIVE" >/dev/null
age --encrypt --recipient "$BACKUP_AGE_RECIPIENT" --output "$ENCRYPTED" "$ARCHIVE"
sha256sum "$ENCRYPTED" > "$ENCRYPTED.sha256"
chmod 600 "$ENCRYPTED" "$ENCRYPTED.sha256"

if [[ -n "${BACKUP_S3_URI:-}" ]]; then
  command -v aws >/dev/null || { echo "AWS CLI is required when BACKUP_S3_URI is set" >&2; exit 1; }
  aws s3 cp "$ENCRYPTED" "$BACKUP_S3_URI/" --sse AES256
  aws s3 cp "$ENCRYPTED.sha256" "$BACKUP_S3_URI/" --sse AES256
fi

echo "Encrypted PostgreSQL backup created: $ENCRYPTED"
echo "Store age identity and database credentials separately from this backup."
