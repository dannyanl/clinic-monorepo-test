# Phase 11 — Enterprise infrastructure and compliance readiness

## Scope and delivery boundary

This phase hardens operational readiness in the application repository. It does not provision cloud infrastructure, configure a customer's hosting account, sign a Business Associate Agreement, conduct a penetration test, or certify legal compliance. Those actions require the selected provider, deployment access, contracts, and jurisdiction-specific review.

## Implemented application controls

- Separate liveness (/health/live) from readiness (/health/ready). Liveness does not depend on the database or Redis; production readiness fails closed if either required dependency is unavailable.
- Preserve the existing /health response contract.
- Add configurable SQLAlchemy connection-pool sizing, overflow, timeout, and recycle settings for PostgreSQL.
- Bound Redis health-check connection and socket timeouts.
- Make Sentry trace sampling configurable and keep send_default_pii disabled.
- Add encrypted PostgreSQL backup and guarded restore scripts under ops/. Backups use PostgreSQL custom archives, age encryption, SHA-256 checksums, and optional S3-compatible upload.

## Database and file backup policy

1. Back up PostgreSQL and medical-file/object storage independently; both are required for a consistent recovery.
2. Encrypt before transfer and storage. Keep encryption identities/keys and cloud credentials in a separate secret manager with restricted recovery access.
3. Store at least one copy in a separate account or failure domain. Enable provider-side versioning and immutable/object-lock retention where supported.
4. Define retention only after legal, contractual, and clinical-record obligations have been reviewed for each market. Do not auto-delete clinical records based on a generic default.
5. Monitor backup age, job result, archive integrity, upload result, and storage capacity. Alert on missed backup windows.
6. A backup is not accepted as recoverable until an isolated restore drill has completed, application smoke tests pass, and RPO/RTO are recorded.

## Recovery objectives

Each customer contract and deployment must set explicit Recovery Point Objective (RPO) and Recovery Time Objective (RTO). Suggested planning targets (not guarantees): database RPO <= 15 minutes only when continuous WAL archiving/PITR is configured and verified; otherwise the RPO is the interval between successful backups. RTO must be measured in a full restore drill and must not be advertised before evidence exists.

## Production topology checklist

- Managed PostgreSQL with TLS, automated backups, point-in-time recovery, tested restore, restricted network access, and monitored storage/connection saturation.
- Shared Redis with TLS on untrusted networks, authentication, private networking, persistence/HA according to workload, and alerting. Do not use in-process rate-limit storage in production.
- Private encrypted object storage for medical files; versioning, lifecycle/retention controls, access logs, and a separate recovery copy.
- At least two application instances behind a TLS-terminating load balancer when availability requirements demand it. Configure trusted proxy addresses explicitly; do not trust arbitrary forwarded headers.
- Centralized structured logs with PHI/credential redaction, restricted access, retention policy, and alerts. Keep clinical audit evidence in the dedicated audit store.
- Sentry or equivalent error monitoring with PII collection disabled and reviewed sampling.
- Separate development, staging, and production accounts/secrets. Rotate credentials with a documented rollback and key-re-encryption plan.

## Capacity and performance

- Establish a baseline with representative synthetic data; never load-test production PHI.
- Measure p50/p95/p99 API latency, error rate, DB pool wait time, DB CPU/connections, Redis latency, worker saturation, queue depth, and object-storage failures.
- Run load and soak tests against staging; test tenant-heavy and large-clinic workloads.
- Add indexes only from query plans and measured bottlenecks. Re-test migration duration and lock impact before release.
- Set pool size from the database connection budget across all application replicas and workers; do not multiply defaults blindly.

## Incident response

1. Triage severity and appoint an incident lead.
2. Contain compromised credentials, sessions, integrations, or infrastructure; preserve forensic evidence.
3. Determine affected tenants, systems, data categories, access window, and exfiltration evidence without copying PHI into chat or tickets.
4. Engage privacy/security/legal owners and hosting providers. Determine notification duties and deadlines per applicable jurisdiction and contract.
5. Restore from a known-good recovery point only after containment and integrity checks.
6. Document timeline, impact, decisions, notifications, corrective actions, and a post-incident review.

## Compliance readiness — not certification

Before onboarding a market, create a jurisdictional applicability matrix covering data controller/processor roles, data residency, subprocessors, cross-border transfers, lawful basis/consent, patient rights, retention, breach notification, access logging, encryption, and contract terms.

- GDPR/UK GDPR: assess territorial scope, controller/processor allocation, DPA, records of processing, DPIA where required, data-subject request workflows, transfer mechanisms, retention, and breach response.
- HIPAA (US): determine whether the organization is a covered entity/business associate; execute required BAAs with every relevant vendor before PHI is handled; complete risk analysis, safeguards, policies, workforce training, contingency plan, and audit controls.
- Other markets: assess local health-data, medical-record retention, hosting/residency, consumer privacy, and breach-notification laws with qualified counsel.

No GDPR, HIPAA, SOC 2, ISO 27001, or other certification/compliance claim may be made solely from this repository checklist. Require independent legal and security assessment plus evidence.

## Release acceptance evidence

- [ ] Production secrets and independent key custody reviewed.
- [ ] Managed database, Redis, and private file storage configured and monitored.
- [ ] Database backup and object-storage backup both verified.
- [ ] Full restore drill completed in an isolated environment.
- [ ] Measured RPO/RTO recorded and approved.
- [ ] Load/soak test results and capacity limits recorded.
- [ ] Alert routing and incident-response exercise completed.
- [ ] Jurisdictional compliance matrix and vendor/BAA/DPA review completed.
- [ ] Security assessment and remediation evidence approved.
