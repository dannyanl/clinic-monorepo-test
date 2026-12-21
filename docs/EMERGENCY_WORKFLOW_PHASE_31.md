# Phase 31 — Emergency care workflow

## Scope
Adds an emergency queue linked to the shared clinical encounter, inpatient admission and surgical case records. A visit cannot exist without an open emergency encounter for the same clinic.

## Workflow
1. Reception/triage staff register the visit and record the clinic's configured triage-system label, acuity band (1–5), chief complaint and arrival time.
2. Queue ordering is acuity ascending, then arrival time. The numeric band is stored with its system label; it is not presented as a universal clinical scale.
3. Nurses/doctors can reassess acuity. Every reassessment is retained as an append-only event.
4. A doctor is assigned to start treatment. The visit can move to observation and retain treatment/handoff events.
5. A doctor/admin closes with a documented disposition: home, inpatient admission, surgery, transfer, or left without being seen. Inpatient and surgery dispositions require the linked inpatient admission or surgical case to exist first.
6. For an inpatient disposition, the emergency visit closes but the shared encounter and checked-in appointment remain open so the inpatient workflow can complete them at discharge. Other dispositions close the emergency encounter and complete its checked-in appointment. A surgical disposition requires a planned/active surgical case for the same patient; its separate surgery encounter remains authoritative.

## Security
- Tenant-scoped reads/writes and doctor-assignment scoping.
- Role checks for triage, treatment, read and disposition actions.
- PHI audit for queue reads and all write operations.
- Database check constraints, foreign keys, unique encounter linkage, and timezone-aware event timestamps.
- Synthetic data only in automated tests.

## Explicit boundaries
This phase does not define a universal triage protocol, automatically diagnose, calculate clinical urgency from symptoms, prescribe medication, execute laboratory/imaging orders, replace vital-sign charting, or provide clinical decision support. The clinic must select and train staff on its locally approved triage protocol. Transfer coordination and external EMS integration are not included.
