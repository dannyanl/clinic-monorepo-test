# Clinical workflow consolidation — Phase 16

## Appointment lifecycle

The appointment API enforces the following lifecycle:

- `pending` → `confirmed` or `cancelled`
- `confirmed` → `checked_in`, `completed`, `no_show`, or `cancelled`
- `checked_in` → `completed`, `no_show`, or `cancelled`
- Terminal states (`completed`, `cancelled`, `no_show`) cannot be reopened through the normal status endpoint.

Receptionists can confirm or cancel appointments and perform check-in; they cannot mark a clinical encounter completed. Doctors can update only their own appointments. Patients can only cancel their own appointments.

## Completed appointment → invoice

The clinic service catalog is now connected to clinic billing through:

`POST /api/v1/clinic-invoices/from-appointment/{appointment_id}`

Example body:

```json
{
  "service_ids": [12, 13],
  "tax_rate": "0.00",
  "discount_total": "0.00",
  "due_date": null,
  "notes": "Consultation services"
}
```

The server:
- Requires clinic administrator or receptionist billing permission.
- Requires an existing, non-deleted, completed appointment in the caller's tenant scope.
- Loads only active catalog services owned by the appointment's tenant.
- Rejects duplicate service IDs and mixed currencies.
- Calculates totals from catalog prices on the server; browser-supplied prices are never accepted.
- Stores service descriptions and prices as invoice-item snapshots, so later catalog edits do not rewrite historical invoices.
- Allows only one invoice per appointment; repeated attempts return HTTP 409.
- Writes the PHI access audit event in the same database transaction as invoice creation.

The frontend service client is in `frontend/src/services/clinicalWorkflow.ts`.

## Payment collection

The invoice can use the existing `POST /clinic-invoices/{invoice_id}/payments` endpoint. Cash/manual payment recording remains available; this phase does not enable or require a paid payment provider. The invoice endpoint enforces outstanding-balance limits and records partial or full settlement.

## Validation

Automated coverage is added in `backend/tests/test_clinical_workflow_phase16.py` for completed-appointment invoicing, server-side tax calculation, duplicate invoice prevention, and the requirement that an appointment be completed before billing.

## Scope still requiring validation or implementation

- The service is selected when generating the invoice, not yet attached to the appointment during initial booking.
- The clinical note, diagnosis, prescription, and consent records remain separate modules; this change does not assert that every one is mandatory before completion.
- End-to-end browser testing and CI must pass before this phase can be closed.
- No production deployment is performed by this change.
