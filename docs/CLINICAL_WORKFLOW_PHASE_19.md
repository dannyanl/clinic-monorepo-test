# Phase 19 — End-to-end clinical workflow closure

Status: IN PROGRESS — baseline audit completed; implementation and acceptance tests pending.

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
