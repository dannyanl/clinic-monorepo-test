# Patient record transfer — Block 2

The patient initiates a request from an active source clinic and explicitly confirms consent. The patient must already have an active membership in the destination clinic; linking alone never transfers records. Same-network transfers are rejected because clinic memberships already provide the intended identity scope. Consent does not release records.

A platform superadmin separately grants a network administrator scope (network-wide) or standalone-clinic administrator scope. Only that source-side administrator can inspect the request and candidate records. The reviewer selects exact resource types and record IDs; the API revalidates patient and source-tenant ownership at approval time.

Approved records are copied into a destination-tenant-scoped imported-record archive. Each copy carries source identifiers, approving user, timestamp, request provenance, and SHA-256 checksum. Source records remain unchanged. Imported copies are not silently written into destination-native clinical modules.

Destination clinical access is not tenant-wide for all staff. The imported-record endpoint requires the existing patient-read permission and an active patient membership in the destination clinic. Clinic administrators follow the clinic patient-visibility policy; doctors see only patients linked to them through their own clinic appointments or medical records. Roles without an established patient-level visibility policy (including reception, nursing, and pharmacy roles) and platform superadmins are denied this PHI endpoint. Each returned record is audited individually. Both patient and clinical import APIs use bounded database pagination (offset, limit, total, has_more); source candidate previews are paginated in the database with a stable resource-type/record-ID order.

Supported structured resources: medical records, clinical encounters/orders, emergency visits, surgical cases, inpatient admissions, lab orders/results, imaging studies/reports, pathology cases/reports, and patient-document metadata.

Important limitation: binary attachments and object-storage files are not copied in this block. File paths, storage paths, and binary payloads are excluded. A later secure file-transfer adapter must copy and verify file bytes before claiming file transfer.

Requests expire after 14 days. Patient submissions are idempotent; imported source records are unique per destination. Audit events record identifiers and counts, not clinical text. Use synthetic demo data only. No HIPAA/GDPR or other compliance certification is claimed; legal, clinical, privacy, and security review is required before real patient data is enabled.
