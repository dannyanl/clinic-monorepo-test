# Phase 7 — Patient Portal

## Delivered
- Added an authenticated patient health landing page at `/my-health`.
- Shows the patient's own upcoming appointments and counts for clinical records and uploaded documents.
- Provides direct navigation to appointments, the read-only patient view of the EHR, consents, profile, and personal documents.
- Added a patient-only document center at `/my-documents`.
- Replaced the obsolete document UI that called legacy, nonexistent medical-record document routes with the existing tenant-scoped `/patient-documents` API.
- Patients can upload supported medical documents, review metadata, and download their own files.
- Added patient navigation entries and a dashboard shortcut.

## Security boundaries
- No new PHI endpoint or database table was introduced. The portal composes existing authenticated endpoints.
- Patient identity is resolved by `GET /patients/me`; the UI never trusts a patient ID from local storage or a URL.
- Appointment, EHR, and document data are loaded using the authenticated session and existing backend ownership/tenant checks.
- Document downloads use the backend's audited download endpoint, which enforces ownership and `no-store` response headers.
- Uploads continue to use the backend's MIME/signature validation, bounded streaming, tenant binding, safe storage paths, and PHI audit logging.
- Existing patient EHR view remains read-only; record creation is limited to clinical staff.
- No changes to production deployment, main branch, original repositories, or PR merge state.

## Validation
- Frontend CI and backend/PostgreSQL CI are required before phase closure.
- Manual verification should cover a patient account, a staff account, and cross-tenant access denial.
