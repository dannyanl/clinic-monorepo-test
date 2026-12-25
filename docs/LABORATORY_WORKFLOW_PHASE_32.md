# Laboratory workflow — Phase 32

## Scope

This phase adds a tenant-scoped laboratory workflow connected to the shared clinical encounter and clinical-order records.

- Clinic-specific test catalog with code, display name, specimen type, unit and reference range.
- Laboratory orders linked to an open clinical encounter and its patient.
- Specimen barcode, collection attribution, receipt attribution and rejection reason.
- Controlled order states: requested, collected, received, result pending, completed and rejected.
- Numeric or qualitative result entry, units, reference range, abnormal flag and an explicitly assigned critical flag.
- Clinician verification with user and timestamp attribution.
- Result amendments are new records linked to the previous verified result; the previous result remains in the history.
- Critical-result acknowledgement is recorded as a separate event by an authorized clinician.
- PHI access audit, tenant scoping, clinic-role permission resource and frontend translations (ES/EN/PT/FR).

## API

Base path: `/api/v1/laboratory`

- `GET /catalog`, `POST /catalog`
- `GET /orders`, `POST /orders`
- `POST /orders/{id}/collect`
- `POST /orders/{id}/receive`
- `POST /orders/{id}/results`
- `POST /orders/{id}/amendments`
- `POST /orders/{id}/verify`
- `POST /orders/{id}/critical-acknowledgement`
- `POST /orders/{id}/cancel`

The `laboratory` permission resource is available in clinic role configuration. Clinic administrators must explicitly grant read/write permissions to the appropriate staff roles. Doctors are restricted to encounters assigned to their own doctor profile. Superadmin PHI access is blocked.

## Safety and operational boundaries

- A critical flag is a workflow marker only. It does not send SMS, email, push, pager or external clinical alerts. The application records an acknowledgement event, but staff must follow the clinic's approved critical-value communication protocol.
- Reference ranges are stored as clinic-configured text. The system does not calculate normality or interpret a value automatically.
- No automatic diagnosis, treatment recommendation, result release to patients, analyzer/LIS interface, HL7/FHIR message exchange, billing, quality-control calibration, reagent management or laboratory accreditation workflow is included.
- Specimen rejection closes that order as rejected; staff must create a new order for a replacement specimen. Orders can be cancelled with a reason before terminal completion. No silent reopening is permitted.
- The catalog and results are tenant-scoped; all tests must use synthetic data in CI.
- This workflow is not a substitute for validated laboratory SOPs, jurisdiction-specific regulations or qualified clinical review.

## Migration

Alembic revision: `0046_laboratory_workflow`, down revision `0045_emergency_workflow`.

## Verification

Automated integration tests cover lifecycle ordering, premature result rejection, specimen rejection, result verification, critical acknowledgement and append-only amendment history. CI results are authoritative for phase completion.
