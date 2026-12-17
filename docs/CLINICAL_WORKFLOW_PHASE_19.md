# Phase 19 — End-to-end clinical workflow closure

Status: CLOSED TECHNICALLY — implementation, migration, acceptance tests, and full CI passed. Manual visual review remains a pre-launch checklist item.

## Goal

Connect the clinical journey while preserving tenant isolation, patient privacy, immutable signed-consent evidence, and historical billing values:

patient -> appointment booking -> check-in -> encounter -> clinical documents/consents (when applicable) -> invoice -> payment -> follow-up/closure.

## Baseline findings

- Appointments do not persist a selected clinic-catalog service. The billing workflow can create an invoice from a completed appointment, but staff must currently choose service IDs at invoice creation.
- Consent signatures are immutable and preserve a versioned template snapshot, but have no appointment/procedure association.
- Patient documents are tenant-scoped and stored durably in PostgreSQL for new uploads, but have no appointment association.
- Existing Phase 16 acceptance tests cover a synthetic end-to-end visit, patient document upload/download, consent signing, and invoice/payment settlement. They do not assert the three associations above.

## Planned implementation

1. Appointment/catalog integration:
   - Allow selecting an active service belonging to the appointment's clinic.
   - Persist the selected service on the appointment, including booking-time service name, duration, price and currency snapshots so later catalog edits do not rewrite the booking history.
   - Validate service tenant and active status on the server; do not trust client-provided prices or durations.
   - Preserve existing appointment types and legacy appointments without a selected service.
   - Allow invoice creation to default to the appointment's saved service snapshot while retaining an explicit, authorized override for additional line items.

2. Appointment-linked consents:
   - Add an optional appointment association to signed consent records.
   - Validate that the appointment belongs to the signing patient and same tenant.
   - Preserve immutable consent template/version/content/signature evidence.
   - Keep signing optional unless a clinic's configured procedure policy explicitly requires it; do not add a universal booking gate.

3. Appointment-linked documents:
   - Add an optional appointment association to uploaded patient documents.
   - Validate patient/tenant ownership on upload and reads.
   - Preserve support for legacy patient-level documents with no appointment.
   - Expose the association in API responses and patient-facing UI.

4. Acceptance:
   - Add PostgreSQL-backed API tests for valid associations, cross-patient/cross-tenant rejection, inactive/foreign service rejection, historical snapshots, legacy unlinked records, and invoice generation.
   - Extend frontend tests/UI flows where feasible.
   - Run all CI jobs on the final phase commit and record exact evidence.

## Safety and compatibility constraints

- All test data must be synthetic; no real patient data.
- No cross-tenant references.
- Do not change or delete existing signed consent evidence.
- Do not overwrite booking-time price snapshots when catalog prices change.
- Existing appointments/documents/consents remain valid with nullable associations.
- No Render or Neon changes, no deployment, no merge to main, and no paid services.

## Closure evidence

Phase is not closed until implementation, migrations, tests, frontend integration, and CI have been reviewed. Any remaining manual visual checks or policy decisions must be explicitly recorded.


## Implemented

### Appointment and catalog

- Booking UI loads active catalog options from the tenant-scoped `GET /api/v1/clinic-services/booking-options` endpoint.
- Appointment creation accepts an optional `clinic_service_id`; the API verifies that the service is active and belongs to the doctor's clinic.
- Selected service duration drives slot availability and appointment end time.
- Appointment stores the selected service ID and immutable booking-time name, duration, price, and currency snapshots. Legacy appointments remain valid with null snapshots.
- Invoice creation automatically includes the appointment's saved service snapshot, even if the catalog item is later renamed, repriced, or archived. Additional active services remain optional, same-tenant, and same-currency.

### Documents and consents

- Patient document uploads accept an optional appointment association and validate patient, appointment, and tenant ownership.
- Document upload responses and patient document lists expose `appointment_id`; the patient UI supports selecting a related appointment and displays the association.
- Consent signing accepts an optional appointment association and validates patient and tenant ownership.
- Signed-consent responses and patient consent history expose the association; the patient UI supports optional appointment selection.
- New appointment-linked consent associations are included in the signature integrity digest. Legacy unlinked signatures retain the original digest format so existing evidence remains verifiable.
- Consent signatures remain immutable. Their appointment foreign key deliberately does not use `ON DELETE SET NULL`, which would require mutating immutable evidence. Appointment deletion is therefore constrained while linked signed evidence exists.
- Consent remains optional by default. No universal appointment or booking gate was added.

### Acceptance and verification

- Added PostgreSQL-backed acceptance coverage for service snapshots, historical invoice pricing after catalog edit/archive, appointment-linked documents and consents, and rejection of cross-patient appointment associations.
- Updated migration verification to require revision `0037_clinical_appt_links` and confirm the new appointment, document, and consent columns and foreign-key behavior.
- Verified code commit: `00ac1c4864a5e32160914e221be4b5e340e05d10`.
- GitHub Actions PR run `49945622317` (#897): all 7 jobs passed:
  - backend-tests: 295 passed, 7 skipped
  - clinical-workflow-postgres
  - postgres-2fa-integration
  - frontend-checks
  - browser-smoke
  - docker-build
  - backup-restore-drill

## Remaining launch checks (not blockers for technical phase closure)

- Manual visual review of the booking, document, consent, and invoice screens across real devices and browsers.
- Clinic-specific consent policy configuration remains a clinical/legal decision; this phase intentionally does not assume every appointment requires consent.
- Existing historical documents and signatures are not automatically linked to appointments. Their associations remain null unless a clinic performs a verified, authorized correction; no historical relationship is inferred.
- The full release gates in phases 20–24 remain open.

## Operational boundary

- Work remains on `audit/medical-files-consents`; PR #1 remains open and unmerged.
- No changes were made to Render or Neon, no deployment was performed, and no paid service or plan was enabled.
- CI uses synthetic test data only. This phase does not establish HIPAA/GDPR compliance or any certification.
