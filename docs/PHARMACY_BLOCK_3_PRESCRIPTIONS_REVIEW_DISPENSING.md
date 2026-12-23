# Pharmacy Block 3 — Prescriptions, pharmacist review and dispensing

This block covers pharmacy roadmap phases 9–12.

## Included
- Tenant-scoped electronic prescriptions with a clinic-unique prescription number.
- Prescriber, patient, optional encounter/medical-record linkage, validity date, dosage, route, frequency, duration, quantity, instructions and refill limits.
- Pharmacist review snapshots with recorded reviewer, findings, acknowledgement and timestamp; a context fingerprint forces a new review if patient allergy text, prescribed-product ingredient data or the clinic's interaction rules change before dispensing.
- Allergy text matching against active ingredient/generic name. Potential matches block dispensing pending prescriber review; this is deliberately conservative and is not a validated allergy terminology service.
- Tenant-maintained drug-interaction rules with mandatory source reference. High/contraindicated rules block dispensing; low/moderate findings require documented pharmacist acknowledgement.
- FEFO dispensing from unexpired batches in the selected warehouse, row locking, stock decrement and immutable stock-movement/dispense-line records in one transaction.
- Partial dispensing, refill allowance accounting, prescription status and dispensing history.
- PHI access audit events for prescription viewing, issue, review and dispensing.
- Role/tenant isolation and UI navigation for doctors, administrators and pharmacists.

## API
- GET/POST /api/v1/pharmacy/prescriptions
- GET /api/v1/pharmacy/prescriptions/{id}
- POST /api/v1/pharmacy/prescriptions/{id}/review
- GET /api/v1/pharmacy/prescriptions/{id}/reviews
- GET/POST /api/v1/pharmacy/interaction-rules
- GET/POST /api/v1/pharmacy/dispenses

## Safety boundaries
- Interaction checking only evaluates rules explicitly curated by the clinic with a cited source. It is not a complete interaction knowledge base and does not evaluate the patient's entire medication history.
- Allergy matching uses the patient's free-text allergy field and must be confirmed by a clinician; it is not a substitute for structured allergy reconciliation.
- No automatic diagnosis, prescribing recommendation, clinical decision or medication substitution is made.
- A hard allergy/high-severity/contraindicated finding cannot be overridden by the pharmacy workflow. It requires correction/clinical reassessment of the prescription.
- Controlled medicine dispensing remains subject to local laws, licensing, identity checks and jurisdiction-specific registers; this block does not certify regulatory compliance.
- Use synthetic patient data in demos and CI. Do not enable PHI transmission to AI providers.

## Migration
- Additive migration: 0052_pharmacy_prescriptions_dispensing.py
- Revision: 0052_pharm_rx_disp
- Parent: 0051_pharm_inventory
- No legacy prescription, medical-record or inventory tables are removed or rewritten.
