# Phase 8 — Automations and communications

## Delivered

- Reminder policies are clinic-owned through tenant_id. Clinic administrators can list, create, and delete only policies belonging to their own clinic.
- Legacy global reminder policies remain in the database with a null tenant and are intentionally ignored. Their ownership is unknown, so they are not copied into a clinic.
- Reminder lead time is validated between 1 and 720 hours. Supported channels are email, SMS, and WhatsApp; unsupported placeholder channels such as push are rejected.
- Each appointment, policy, and channel has a unique delivery record. A successful channel is not sent twice, while failed attempts can be retried.
- The dispatcher filters by tenant, active tenant status, appointment status, and soft deletion.
- Reminder date/time is rendered using the clinic IANA timezone, with UTC fallback.
- A PostgreSQL advisory lock prevents concurrent reminder dispatchers across API workers.
- The scheduler retains no-show and post-appointment survey jobs.

## Operations

- Email uses the configured SMTP transport.
- SMS and WhatsApp require their corresponding Twilio configuration.
- Unconfigured or rejected transports produce failed delivery records and remain retryable.
- The reminder dispatcher runs every 15 minutes.
- This phase does not configure credentials, send external test messages, deploy, or merge the PR.

## Review required

The next interaction must run CI against the phase 8 commit, inspect the migration on PostgreSQL, verify tenant isolation and reminder idempotency, fix all failures, and only then close the phase.
