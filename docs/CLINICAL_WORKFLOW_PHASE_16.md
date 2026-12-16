# Clinical workflow consolidation — Phase 16

## Integrated lifecycle

The core clinic workflow is connected across appointment operations, clinical records, patient documents, consent, billing, payment collection, and notifications.

### 1. Appointment → reception → consultation

The API enforces the lifecycle:

- `pending` → `confirmed` or `cancelled`
- `confirmed` → `checked_in`, `no_show`, or `cancelled`
- `checked_in` → `completed`, `no_show`, or `cancelled`
- Terminal states cannot be reopened through the normal status endpoint.

The frontend now follows the valid transitions:
- Reception or the assigned doctor can confirm a pending appointment.
- Reception or the assigned doctor can check in a confirmed appointment.
- The assigned doctor can open the consultation workflow for a checked-in appointment.
- The consultation modal saves the medical record and prescriptions before enabling the completion action.
- The backend independently rejects completion unless the appointment is checked in and a medical record is already linked to that same patient, doctor and appointment.
- If the doctor reopens an encounter that already has a linked record, the UI detects that record instead of attempting to create a duplicate.

Appointment confirmation email is now sent when the appointment is actually confirmed, not when a pending booking is first created. Cancellation notifications remain tied to cancellation.

### 2. Consultation → medical record → prescription/certificate

The consultation modal creates a medical record linked to the appointment and supports:
- Chief complaint, diagnosis, treatment plan, notes and ICD-10/ICD-11 codes.
- Prescriptions stored with the medical record.
- Optional medical certificate issuance.
- Prescription PDF download through the registered `/medical-records/{record_id}/pdf` endpoint.

The backend now persists ICD classification codes on record creation, locks the linked appointment while validating the encounter, and returns HTTP 409 when a second medical record is submitted for the same appointment.

### 3. Patient documents and consent

- Patients can upload and download documents through their patient-document area.
- Staff can manage files attached to medical records, with the existing tenant and PHI authorization checks.
- The patient consent page now uses the current API contract: it loads the full versioned template, displays the document body, accepts a typed signature, and tracks the signed template version.
- The administrator consent-template screen creates templates and publishes edits as new versions. It no longer calls unsupported delete/active-toggle operations; historical signatures retain their version.

Consent remains a patient-level signature, not an appointment-bound signature. The application does not yet enforce a particular consent as a prerequisite for completing every appointment; clinics must decide which procedures require which consent.

### 4. Completed appointment → invoice → payment

The clinic service catalog is connected to billing through:

`POST /api/v1/clinic-invoices/from-appointment/{appointment_id}`

The server:
- Requires administrator or receptionist billing permission.
- Requires an existing, non-deleted, completed appointment in the caller's tenant scope.
- Loads only active catalog services owned by the appointment's tenant.
- Rejects duplicate service IDs and mixed currencies.
- Calculates totals from catalog prices on the server; browser-supplied prices are never accepted.
- Stores service descriptions and prices as invoice-item snapshots.
- Allows only one invoice per appointment; repeated attempts return HTTP 409.
- Writes the PHI audit event in the invoice transaction.

The Payments screen now:
- Lists clinic invoices.
- Creates an invoice from a completed appointment using selected active catalog services.
- Applies tax and discount values that are recalculated by the backend.
- Records full or partial payments using cash, card, bank transfer, insurance, or other methods.
- Downloads the invoice PDF and displays the remaining balance.

The invoice flow records payments; it does not require or configure a paid external payment gateway.

### 5. Validation evidence

Latest verified code commit: `23110775236f3ee7c0abde74a91fc4fd4548a99e`.

Both final CI workflows passed:
- Push run #786: https://github.com/dannyanl/clinic-monorepo-test/actions/runs/49907068490
- Pull request run #787: https://github.com/dannyanl/clinic-monorepo-test/actions/runs/49907078735

Final evidence:
- Backend suite: 293 passed, 7 skipped.
- Frontend: TypeScript check, frontend tests and production build passed.
- PostgreSQL: production migrations, 2FA row locking, and phase-16 clinical/document acceptance tests passed.
- Backup recovery: encrypted PostgreSQL backup, checksum verification, isolated restore, content digest comparison and non-empty-target safety guard passed.
- Browser: Playwright login, clinic onboarding and protected billing route smoke passed.
- Docker: backend/frontend images built and the complete container stack smoke test passed.

## Phase 16 operational hardening (current implementation)

### Durable patient-document storage

Migration `0036_patient_document_database_storage` adds a PostgreSQL binary column for the canonical document payload. New uploads store validated bytes only in the database in the same transaction as document metadata and the PHI audit event; they no longer depend on a local writable filesystem. Downloads read the durable database payload. Metadata listings defer the binary column to avoid loading file contents unnecessarily. Existing pre-migration rows are classified as legacy filesystem records and remain downloadable only while their original file still exists; those records must be re-uploaded or migrated from a still-available source before any old files are retired. Database storage is persistent across service instances but consumes the Neon database storage quota; monitor usage and enforce the configured upload limit.

### Backup and recovery validation

CI now provisions an isolated PostgreSQL source and restore database, generates a temporary `age` keypair, creates an encrypted `pg_dump`, verifies the checksum, restores to an empty database, and compares synthetic row count and content digest. It also verifies that the restore script refuses a non-empty target. This is a repeatable synthetic recovery drill, not a backup of production or proof of a live Neon recovery.

### Automated clinical acceptance coverage

`backend/tests/test_clinical_workflow_phase16.py` exercises the multi-role API lifecycle with synthetic clinic, doctor, patient and receptionist accounts: appointment confirmation/check-in, consultation and prescription persistence, patient medical-record access, document upload/download, consent signing, duplicate encounter rejection, completion, catalog-based invoice creation, partial payment, overpayment rejection and final settlement. The Playwright smoke in `frontend/e2e/smoke.mjs` verifies browser login, the clinic-onboarding gate and access to the protected billing screen. It complements the API acceptance test; it does not claim every clinical action was repeated through browser controls.

## Phase 16 closure and scope boundaries

<badge color="success">Closed — implementation and CI validated</badge>

The phase-16 acceptance criteria are complete on the working branch. All seven CI jobs passed on both push and pull-request events, including the multi-role API lifecycle, PostgreSQL migration/integration, encrypted backup/restore drill, browser smoke, frontend checks and Docker stack smoke test.

The following are explicitly tracked as next-phase product refinements rather than hidden or claimed as complete:

1. Catalog services are selected when the invoice is created, not during initial appointment booking.
2. Consent signatures are versioned and patient-scoped, but are not associated with a specific appointment. A universal completion gate is intentionally not imposed because consent requirements depend on the procedure and clinic policy.
3. Patient documents can be associated with a patient or medical record, but are not automatically attached to a particular appointment.

### Production-use conditions

This phase was validated in isolated CI environments using synthetic data. It did not validate a live Neon recovery or a deployed Render environment. Before real patient data is used:
- Apply migration `0036_patient_document_database_storage` through a reviewed deployment.
- Re-upload or migrate any legacy filesystem documents while their original files are still accessible; legacy files are not magically recovered from an ephemeral disk.
- Confirm database storage capacity, backup retention and restore procedures in the deployment environment.
- Complete clinic-specific privacy, retention and operational reviews.

No production deployment was performed. The work remains on `audit/medical-files-consents`; `main`, Render and Neon production resources were not modified.
