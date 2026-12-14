# Business continuity and disaster recovery runbook

## Preconditions

- Recovery operator is authorized and uses a dedicated break-glass account with MFA.
- Database credentials, age identity, and object-storage recovery credentials are retrieved from the approved secret manager.
- Recovery takes place in an isolated account/network. Do not restore over production during the initial drill.
- Record incident ID, operator, UTC start time, source backup IDs, and approvals. Do not put patient data in the record.

## PostgreSQL backup

Run from a secured runner with PostgreSQL client tools and age installed:

~~~bash
export DATABASE_URL='postgresql://...'
export BACKUP_AGE_RECIPIENT='age1...'
export BACKUP_DIR='/secure/backup/staging'
export BACKUP_S3_URI='s3://private-clinic-backups/postgres'
./ops/backup_postgres.sh
~~~

The script creates a custom-format dump, verifies its archive directory, encrypts it with age, writes a SHA-256 checksum, and optionally uploads both objects. The bucket must have encryption, versioning, restricted access, and a separately configured retention/immutability policy.

## Restore drill

Create a new empty PostgreSQL database in the isolated recovery environment. Retrieve the age identity from the secret manager, then:

~~~bash
export BACKUP_FILE='/secure/backup/staging/clinic-postgres-YYYYMMDDTHHMMSSZ.dump.age'
export AGE_IDENTITY_FILE='/secure/recovery/backup.agekey'
export RESTORE_DATABASE_URL='postgresql://.../clinic_restore_drill'
export RESTORE_CONFIRM='RESTORE_TO_EMPTY_DATABASE'
./ops/restore_postgres.sh
~~~

The restore script does not use destructive clean/drop flags. It checks that the target database has no user tables and is intended for isolated recovery drills.

After restore:
1. Verify Alembic revision and schema consistency.
2. Start an isolated application deployment pointed only at the restored database and recovered object store.
3. Run authentication, tenant isolation, patient-record read, document download, consent audit, billing, and notification smoke tests using synthetic test accounts/data.
4. Compare expected record counts and selected integrity checks without exporting PHI into logs.
5. Record actual recovery duration and the newest recoverable transaction timestamp. Calculate measured RTO/RPO.
6. Destroy the isolated drill environment according to approved data-handling policy; retain only sanitized evidence.

## Object storage

Database and medical files are separate recovery domains. Use the storage provider's versioning/replication/backup mechanism and test restoration of representative objects and metadata. Confirm that restored object keys map to the restored database rows and that private ACLs remain private.

## Failure and escalation

If integrity cannot be established, stop. Do not switch production traffic to an unverified restore. Escalate to the incident lead, database owner, security/privacy owner, and provider support. Preserve the original backup and logs for investigation.
