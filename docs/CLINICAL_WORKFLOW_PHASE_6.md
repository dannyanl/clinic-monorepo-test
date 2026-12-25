# Clinical workflow modernization — Phase 6

## Scope delivered
Medical records support structured observations per consultation:
- Blood pressure (systolic/diastolic, mmHg), stored as a pair.
- Heart rate (bpm) and respiratory rate (breaths/minute).
- Temperature (°C) and oxygen saturation (%).
- Weight (kg) and height (cm).
- BMI calculated from the encounter measurements; the derived value is not persisted.

## Validation and compatibility
- Measurements are optional, preserving historical records and consultations where a measurement was not taken.
- API validation rejects out-of-range measurements and incomplete or inverted blood-pressure pairs.
- Partial updates validate the merged blood-pressure pair to prevent inconsistent persisted state.
- Nullable columns preserve existing data; no backfill or destructive rewrite is needed.
- Existing tenant ownership, doctor assignment, permissions, PHI audit logging, and superadmin PHI denial remain in the existing record endpoints.

## UI
The medical-record form captures the observations. Expanded records show only captured values and calculated BMI when both weight and height exist.

## Verification
Automated API tests cover persistence/readback, BMI calculation, invalid ranges, incomplete blood pressure, and partial-update consistency. The phase remains pending review until all CI jobs, including PostgreSQL migration/integration, pass.
