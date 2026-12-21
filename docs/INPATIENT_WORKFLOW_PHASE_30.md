# Phase 30 — Inpatient care and bed management

## Scope
This phase adds tenant-scoped inpatient operations on top of the clinical encounter core.

- Inpatient units: general, ICU, step-down, pediatric, maternity, emergency and other.
- Bed inventory: standard, isolation, ICU, pediatric, maternity and other; available, maintenance or blocked states.
- Admissions tied to an open inpatient/emergency encounter, patient and attending physician.
- Bed assignment with row locking and a database partial unique index preventing more than one active admission per patient.
- Bed transfers with source/destination, reason, timestamp and responsible user.
- Append-only nursing notes with note category, shift, observations and optional pain score.
- Controlled discharge requiring clinical summary, discharge condition and instructions; closes the inpatient encounter and completes a checked-in linked appointment.
- PHI audit events for admission, chart reads, notes, transfers and discharge.
- Role boundaries: clinic admins configure units/beds; admins, doctors and nurses admit; admins/doctors/nurses document nursing notes and transfers; admins/doctors discharge. Doctors are scoped to their own assigned admissions.
- Frontend bed board and inpatient workspace, translated in Spanish, English, Portuguese and French.

## Data protection and integrity
- All records are tenant-scoped; patient/encounter/doctor/bed relationships are validated inside the same tenant.
- A bed is not available when an active admission points to it, regardless of its maintenance flag.
- Occupied beds cannot be blocked or moved into maintenance.
- A patient cannot have two active admissions; database-level partial uniqueness protects concurrent requests.
- Transfers lock the admission and destination bed; admissions lock the patient and assigned bed.
- Discharged admissions cannot receive new nursing notes or transfers. Discharge cannot be repeated.
- Historical transfers and nursing notes are retained as part of the admission record.

## Explicit limitations
- Medication administration, MAR/eMAR, clinical observation charts with escalation rules, physician order execution, nutrition, billing and insurance authorization are not part of this phase.
- The nursing note is a clinical narrative record, not a replacement for a validated medication administration record or a jurisdiction-specific nursing flowsheet.
- Bed occupancy is derived from active admissions; there is no external real-time bed-management integration.
- No clinical decision support or automatic discharge suitability determination is performed.
- Only synthetic data is used in automated tests. No production database or infrastructure is changed.
