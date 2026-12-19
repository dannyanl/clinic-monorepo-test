# Phase 9 — Clinical billing and medical interoperability

## Separation
This phase adds clinic-to-patient billing and clinical data interoperability. It is separate from SaaS clinic subscription billing (SaaSInvoice, SaaSSubscription and /billing/*). Clinical invoices, payments and insurer claims never alter SaaS subscription state.

## Clinical billing
- Tenant-scoped invoices with unique per-clinic invoice numbers, line items, quantities, unit prices, tax rates, discounts, currency and issue/due dates.
- Totals are calculated server-side with decimal arithmetic and two-decimal rounding. Client totals are never trusted.
- PDF invoice rendering with itemized totals and balance, plus partial/full payment recording, method/reference, balance validation and row locking.
- Insurance claim lifecycle tied to the patient's coverage and clinic invoice, with guarded state transitions, aggregate outstanding-balance ceilings, duplicate-number protection and approved-payment posting.
- Invoice, payment and claim access is written to PHI audit logs. Financial records have no delete endpoint.

## FHIR R4
- Read-only FHIR R4 CapabilityStatement and patient-scoped Bundle export.
- Bundle includes Patient, Practitioner, Appointment, Encounter and vital-sign Observation resources when source data exists.
- Patient self-export is limited to their own profile; doctors must have an appointment assignment; clinic staff are restricted to the selected active tenant.
- Exports are PHI-audited. No third-party endpoint is called and no clinical data is sent outside the clinic.

## API
- POST /api/v1/clinic-invoices — issue invoice.
- GET /api/v1/clinic-invoices and GET /api/v1/clinic-invoices/{id} — list/read.
- GET /api/v1/clinic-invoices/{id}/pdf — audited PDF invoice.
- POST /api/v1/clinic-invoices/{id}/payments — record payment.
- POST /api/v1/clinic-invoices/{id}/claims — create insurer claim draft.
- PATCH /api/v1/clinic-invoices/claims/{id} — advance claim lifecycle.
- GET /api/v1/integrations/fhir/metadata — FHIR R4 CapabilityStatement.
- GET /api/v1/integrations/fhir/Bundle?patient_id=... — patient export Bundle.

## Deployment
Run Alembic revision 0033_clinic_billing_claims (file 0033_clinic_invoices_insurance_claims.py). No new third-party credentials or outbound network access are required. Confirm local currency, tax policy and insurer submission requirements with the clinic before issuing invoices; this phase does not claim tax or payer-network certification.
