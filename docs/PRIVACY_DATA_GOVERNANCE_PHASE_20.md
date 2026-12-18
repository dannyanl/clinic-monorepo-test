# Phase 20 — Privacy rights and data governance

Status: CLOSED TECHNICALLY — implementation, acceptance tests, PostgreSQL migration validation, and full CI passed.

## Scope

Complete the existing privacy foundation without duplicating it:
- Self-service data export and formal export requests.
- Reviewed correction requests for approved identity/contact fields.
- Deletion/access-closure requests with explicit clinical and financial retention safeguards.
- Per-clinic retention schedules and non-destructive preview.
- Audited access to privacy requests, retention configuration, exports, and PHI audit history.

## Implemented

### Privacy requests
- `POST /api/v1/compliance/data-requests` accepts `export`, `rectification`, and `delete`; the legacy `/me/data-request` path remains as an alias.
- `GET /api/v1/compliance/me/data-requests` returns only the authenticated user's own requests.
- Tenant admins can list and review requests only inside the active tenant.
- Request decisions are recorded with reviewer, review timestamp, and decision notes.
- A requester cannot review their own request.
- Export requests must be approved before a request-specific download. The request is marked completed when the owner downloads it.

### Rectification
- Approved corrections can update the account name/phone and patient identity fields (DNI, birth date, country code, preferred language).
- Email changes are excluded because they require a separate verified-email flow.
- Diagnoses, prescriptions, clinical notes, signed consent evidence, and financial records cannot be rewritten through the privacy correction endpoint.
- Changes are logged in the immutable PHI access audit stream.

### Deletion / closure
- Approval revokes active refresh tokens, increments the user's token version, deactivates the account, and soft-deletes the patient profile from ordinary clinic workflows.
- The request status is `retained`, not falsely reported as erased.
- Clinical records, patient documents, signed consents, invoices, payments, insurance claims, and immutable audit evidence are retained. This phase does not physically purge them or determine a country's legal retention period.
- The clinic must document the applicable retention/legal-hold basis before any future disposition.

### Data export
- Self-service export contains the user's account and patient profile, appointments, medical records, prescriptions, medical certificates, insurance records, payments, clinic invoices and line items, signed consents, PHI access history, policy acceptances, and privacy request history.
- Database-backed patient-document binary content is included as Base64.
- Legacy filesystem attachments are listed as metadata only; their binary content requires a separately verified file-store export.
- Responses use no-store/no-cache headers and are audited.

### Retention and audit
- Migration `0038_privacy_rights_retention` adds review metadata to data requests and the `data_retention_policies` table.
- Each clinic can configure retention days, enablement, legal hold, and notes for appointments, medical records, patient documents, consent signatures, billing records, and audit logs.
- Preview returns candidate counts and cutoff dates. It never deletes or modifies records; execution remains manual review only.
- PHI audit log reads are themselves audited. Clinic scope and action filters are enforced.
- Retention configuration and previews are recorded in the general immutable activity audit.

## Safety boundaries

- Tests use synthetic records only.
- No cross-tenant request review or retention-policy visibility.
- No automated purge, physical deletion, or change to immutable clinical/consent/audit evidence.
- No jurisdiction-specific retention duration is preselected.
- This work is not a legal opinion and does not establish GDPR, HIPAA, or other regulatory compliance.

## Verification

Final verification on code commit `3cd2f513e47e36c7ab05464c99f8eee36e33d879`:

- GitHub Actions run `50199959619`: **success, 7/7 jobs**.
- Backend: **303 passed, 7 skipped**, 605 warnings.
- PostgreSQL migration and TOTP integration: success; Alembic head `0038_privacy_rights_retention`.
- Clinical workflow PostgreSQL integration: success.
- Frontend TypeScript, tests, and production build: success.
- Playwright browser smoke: success.
- Docker image builds and complete stack smoke: success.
- Encrypted backup/restore drill: success.

Acceptance tests cover:
- Tenant-scoped request handling and self-review rejection.
- Rectification allowlist and preservation of clinical notes.
- Deletion approval, session revocation, and retained evidence.
- Approved export lifecycle and database-backed document content.
- Tenant-scoped retention configuration, legal hold, preview-only behavior, and no deletion.

## Remaining launch gates

- Legal/privacy owner must approve each clinic's retention schedule and legal-hold process for its markets.
- Legacy filesystem attachment content needs a verified export/migration path.
- Clinical-record amendments need a separately governed addendum/correction workflow.
- No Render/Neon changes, deployment, merge to `main`, or paid services are part of this phase.


## Repository / deployment state

- Phase changes remain on `audit/medical-files-consents`; PR #1 remains open and unmerged.
- `main` is unchanged.
- Render and Neon were not modified; no deployment or paid service was used.
