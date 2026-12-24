# Patient identity — Block 4: secure medical attachment transfer

## Scope
Adds a second, explicit approval step for binary files attached to a patient-document record already approved in a cross-network transfer. The source file is read through the existing private storage service and copied into destination-tenant-owned private storage. The source file and source record are never moved or deleted.

## Workflow
1. The patient submits the cross-network request and confirms consent using the Block 2 workflow.
2. A source network/clinic administrator selects and approves the patient-document metadata in the existing review UI.
3. For each selected patient document, the UI calls:
   - POST /api/v1/patient-record-transfers/origin/{request_id}/attachments/{document_id}/approve
   - GET /api/v1/patient-record-transfers/origin/pending-attachments (persistent retry inbox)
4. The API rechecks the source grant, request state, patient/source ownership, the approved transfer item, the imported metadata record, active source/destination clinics, and active patient memberships. The review fingerprint binds safe metadata to the exact binary SHA-256 and byte size; changed bytes are rejected.
5. The binary is read from the source database/object store/private filesystem through the storage service, validated again, size-bounded, SHA-256 hashed, and copied under a destination-tenant-specific private storage prefix.
6. Destination patient and authorized clinic staff can list attachment metadata and download only through:
   - GET /api/v1/patient-record-transfers/destination/attachments
   - GET /api/v1/patient-record-transfers/destination/attachments/{attachment_id}/download

## Security and integrity
- No source storage path, bucket key, or direct source URL is returned to the destination.
- No public or pre-signed object URL is created; downloads are proxied through the API.
- Source-side copy requires the same explicit network/clinic reviewer grant as transfer review.
- Binary copying is permitted only when the corresponding patient_document metadata was explicitly approved and imported for that same request.
- Destination listing/download requires active destination membership. Patients can access only their own attachments. Clinic admins use the clinic patient-read permission. Doctors additionally need an appointment or medical-record relationship with the patient. Superadmins and roles without a defined patient-level policy are denied.
- File type/structure is revalidated. The source-review checksum binds the metadata to the exact binary SHA-256 and size; the copy step rechecks that fingerprint, configured upload size limits apply, and copied bytes are verified against SHA-256 and stored size on every download.
- Destination metadata records source document, source/destination clinic, transfer request, approver, copier, timestamp, size, and checksum. PHI export/read/download events are audited.
- Duplicate copies for the same source document and destination clinic are prevented by a database uniqueness constraint. Concurrent duplicates return an existing result or a controlled conflict.
- If database persistence fails after the object copy, the endpoint attempts compensating deletion of the copied object. Storage cleanup failures require operational reconciliation; no distributed transaction is claimed.

## API and UI behavior
- The source administrator selects a patient_document record in the existing approval UI. After the structured record approval succeeds, the UI invokes the binary-copy endpoint for each selected patient document. Failed copies remain in an audited source-side pending inbox across page reloads and can be retried idempotently.
- Destination attachment metadata appears alongside its imported patient-document record, with a download action.
- If a binary copy fails after structured metadata approval, the UI reports the partial outcome; the metadata copy is not rolled back. The source-side copy endpoint is idempotent, so a retry can safely return an existing copy or attempt the copy again.
- Pagination is bounded and visibility filtering is applied in the database before results are returned.

## Migration
- Alembic revision: 0059_patient_transfer_files.
- Adds patient_transferred_attachments with unique destination/source/document identity and a positive-size check.
- Does not modify or delete source patient_documents.

## Validation and limitations
- Tests cover filename path stripping, empty and unsupported file rejection, destination admin listing, and denial for roles without patient-level access.
- CI must pass on the final PR HEAD, including PostgreSQL migrations, backend tests, frontend checks, Docker, and browser smoke.
- Synthetic data only. Do not enable real PHI based only on CI. Independent security review and clinical/legal/privacy approval remain required.
- Object storage and database do not share a distributed transaction. Compensation is attempted on persistence failure; orphan-object reconciliation remains an operational control.
- The copied attachment is an archival import and is not automatically attached to a native destination clinical encounter or module.
- No HIPAA/GDPR or other certification is claimed.
