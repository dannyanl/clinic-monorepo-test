# Phase 36 — Final validation, documentation and commercial demo readiness

## Purpose
Prepare a controlled, honest, repeatable Clinix demonstration and handoff. This phase does not certify the product for production, establish regulatory compliance, authorize a deployment, activate paid services, or merge prior draft pull requests.

## Scope and deliverables
1. Consolidate the repository's operational entry points and documentation.
2. Define release gates for security, privacy, tenant isolation, data integrity, backup/restore, observability and rollback.
3. Define a synthetic-data-only demonstration procedure and operator checklist.
4. Record tested capabilities separately from limitations and items requiring customer/legal/vendor decisions.
5. Define a sales-demo narrative that avoids unsupported clinical, security and compliance claims.
6. Run the complete CI suite on the final phase branch head and record exact evidence.

## Current technical evidence
The Phase 35 branch head was validated by GitHub Actions workflow run 51066713982 for commit 0b0300c3fd2de32feb7e8dd229f3fa194fcfca63:
- 7/7 jobs succeeded.
- Backend: 364 passed, 7 skipped.
- Clinical PostgreSQL integration: 52 passed.
- PostgreSQL MFA/migration integration: 7 passed.
- Frontend: 14 test files, 48 tests passed; TypeScript and production build passed.
- Browser login/protected-route smoke passed.
- Docker Compose validation, backend/frontend image builds and complete stack smoke passed.
- Encrypted backup/isolated restore drill passed.

This is CI evidence for the exact Phase 35 commit. Phase 36 was subsequently validated on commit `8490f87d6dd989753c55022b4b5a77d9e752e9de` by workflow run `51068164697`, with 7/7 jobs successful. The integration PR targeting the Render-configured demo branch also passed 7/7 jobs in workflow run `51068188400`. These results do not establish a live deployment or complete manual acceptance of every role and workflow.

## Product capability map
The product scope includes SaaS tenant administration, staff and patient workflows, clinical encounters/consultations, surgery/operating-room workflows, inpatient units and beds, emergency/triage, laboratory, imaging/radiology, pathology, pharmacy/inventory and a supervised AI assistant. The exact feature and role availability must be demonstrated from the current build; documentation or a passing test alone is not a substitute for an authenticated user acceptance test.

### Known boundaries to disclose
- Imaging does not provide a DICOM/PACS archive, modality worklist integration, HL7/FHIR device integration or automated image interpretation.
- AI is opt-in and disabled by default. It is not a diagnostic, prescribing, triage or autonomous clinical decision system. AI-generated drafts require qualified human review and are not automatically written to the EHR.
- Inpatient nursing narrative notes do not constitute a medication administration record (MAR/eMAR) or a regulated flowsheet.
- External laboratory, imaging, pathology, pharmacy, insurance, payment and government-system integrations must not be claimed unless separately implemented and verified in the target environment.
- Billing, insurance adjudication, e-prescribing, controlled-substance workflows, jurisdiction-specific coding and tax invoicing require country-specific validation.
- No claim of HIPAA, GDPR, SOC 2, ISO 27001 or other certification is made by the codebase or CI results.

## Release gates — all required before a real clinic goes live
### Security and privacy
- [ ] Complete a role-by-role authenticated acceptance test using non-production accounts.
- [ ] Verify tenant and branch isolation for every clinical, financial, file and administrative resource.
- [ ] Verify MFA enrollment/recovery, session revocation, account lockout and privileged access.
- [ ] Confirm secrets are only in the deployment secret manager; rotate any exposed or shared credentials.
- [ ] Confirm private object storage, signed/authorized downloads, file type/size limits and audit events.
- [ ] Review logs, traces, analytics and error reporting for PHI leakage.
- [ ] Complete a threat model and independent penetration test; resolve critical/high findings.
- [ ] Define retention, deletion, export, access requests, incident response and breach notification procedures.
- [ ] Obtain jurisdiction-specific legal/privacy review and required processor agreements/BAA/DPA before processing real patient data.

### Reliability and operations
- [ ] Verify production migrations against a production-like isolated database and document rollback/forward-fix strategy.
- [ ] Configure monitored backups, retention, encryption, off-site storage and restore drills with measured RPO/RTO.
- [ ] Configure uptime, latency, error-rate, queue, database, storage and capacity alerts.
- [ ] Verify TLS, domain, CORS, rate limits, health checks, worker scheduling and environment-specific settings.
- [ ] Confirm disaster recovery contacts, on-call ownership and incident runbooks.
- [ ] Verify no demo/test fixtures, bootstrap credentials or debug settings are present in production.

### Clinical and customer acceptance
- [ ] Have clinicians validate workflows, terminology, consent, signatures, amendments and audit trails.
- [ ] Validate local medication catalog, formulary, dispensing rules, controlled substances and pharmacy regulations.
- [ ] Validate clinical safety, emergency escalation and downtime procedures.
- [ ] Complete accessibility, language, time zone, currency and local date/time checks.
- [ ] Obtain written acceptance from the clinic's designated clinical, privacy and operational owners.

### Commercial readiness
- [ ] Approve actual subscription prices, taxes, plan limits, cancellation/refund terms and support commitments.
- [ ] Verify payment provider and webhook behavior before enabling checkout; no payment activation is implied here.
- [ ] Prepare a customer agreement, privacy notice, data-processing terms, SLA and support policy.
- [ ] Define onboarding, migration, training, customer support, data export and termination processes.
- [ ] Use only approved claims and synthetic demonstration data.

## Synthetic demo procedure
1. Use a dedicated demo environment and a database containing synthetic patients and encounters only.
2. Never import production exports, screenshots, backups, real email addresses, phone numbers or patient identifiers.
3. Create separate demo accounts for platform administrator, clinic administrator, physician, nurse, receptionist, pharmacist, laboratory, imaging and other roles actually supported.
4. Verify each role sees only its permitted menus, records and actions.
5. Walk through the demo scenario in `docs/PHASE_36_DEMO_OPERATIONS_RUNBOOK.md`.
6. Reset demo records between external demonstrations using a documented, tested reset method. Never reset a customer database.
7. Keep AI disabled for public demos unless a separately approved, non-PHI provider configuration is intentionally used. Never enter real patient data into an AI demo.
8. After the demo, revoke temporary accounts/tokens and inspect audit logs.

## CI and closure criteria
- [x] All required CI jobs passed on the exact Phase 36 branch head (run `51068164697`, 7/7). The integration PR to the demo branch also passed 7/7 (run `51068188400`).
- [ ] No unresolved critical/high security finding is introduced by this phase.
- [x] README links to the phase 36 readiness and demo runbook documents.
- [x] Documentation distinguishes CI checks from manual/production verification.
- [ ] PR remains Draft and unmerged unless the repository owner separately authorizes merge.
- [ ] No production deployment, infrastructure mutation, paid service activation or customer-data migration occurs as part of this phase.

## Final status
Phase 36 automated validation and demo-readiness documentation are complete for the recorded branch head. Manual role-by-role acceptance, independent security assessment, clinical/legal approval, vendor integrations and live infrastructure checks remain open go-live blockers; they cannot be marked complete from repository CI. The merge into `audit/medical-files-consents` does not itself deploy the Render services.
