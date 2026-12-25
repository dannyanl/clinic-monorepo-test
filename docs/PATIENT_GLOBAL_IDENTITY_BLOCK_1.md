# Patient Global Identity — Block 1

## Scope

This block establishes one global patient account and a tenant-scoped membership list. It supports recognition across clinics in the same configured network and patient-authorized demographic linking to a clinic in another network.

## Data model

- `Patient.global_id`: stable UUID-like public identity key, unique per patient record.
- `User.active_tenant_id`: patient-selected clinic context. The original `User.tenant_id` remains the account's home tenant; staff tenant behavior is unchanged.
- `PatientClinicMembership`: one active/revoked relationship between the global patient record and a clinic. Membership records contain the source (home, network, patient opt-in), primary marker, consent timestamp and revocation timestamp.
- Existing patient records are backfilled with a home membership and active memberships for other active clinics in the same configured `TenantNetwork`.

The patient remains one `User` and one `Patient` record. No shadow login accounts are created for additional clinics.

## Behavior

1. Creating/registering a patient in a clinic creates the home membership and memberships for active clinics in the same network.
2. Clinic staff can recognize an existing patient by the global account email. The existing account is not duplicated.
3. A patient can link another active clinic from Profile. The operation requires the patient's current password and records `consented_at`. If that clinic belongs to a network, the opt-in links the patient's basic identity to every active clinic in that network.
4. A patient can switch the active clinic. The operation rotates the token version, revokes old refresh sessions and issues tokens bound to the selected clinic membership and signed clinic slug, which the frontend sends as tenant context.
5. Patient directory results are filtered by active membership.
6. Clinics other than the demographic home clinic receive only basic demographics. DNI, document issuing country, blood type, allergies and notes are redacted.
7. An identity-document issuing country (`identity_country_code`) plus national-ID match blocks a second account and asks the patient to recover the existing account. This is duplicate prevention, not proof of identity; records are never automatically merged. If the patient supplies neither identifier, global email uniqueness remains the duplicate guard.

## Security boundaries

- A membership grants access to the shared patient identity/basic demographics only.
- It does not grant access to another tenant's appointments, consultations, prescriptions, documents, laboratory results, imaging, hospitalizations or other clinical records.
- Patient-controlled clinic switching does not change the ownership of historical records.
- Clinic-specific clinical data remains tenant-scoped.
- Deleting a patient from one clinic revokes that clinic membership. The global account is soft-deleted only when no active clinic memberships remain.
- No clinical records or PHI are transferred by this block.

## Migration

Alembic revision: `0056_patient_global_identity`, following `0055_pharm_return_cash`.

The migration backfills global IDs and patient memberships for existing patients. It does not merge duplicate accounts or move clinical records.

## Validation

Automated coverage is added for:
- Same-network visibility across clinics.
- Redaction of clinical fields outside the home clinic.
- Patient-initiated cross-network linking with password confirmation.
- Switching the active clinic and using the new token.
- Rejection of a second account with a matching country-scoped national identifier.

## Deferred to Block 2

- Granular consent and revocation for clinical record exchange.
- Patient-initiated transfer requests and clinic acceptance/verification where required.
- Secure transfer of clinical records and documents.
- Audit of every record transfer and external clinical access.
- Integration and reconciliation across clinical modules.
- Duplicate-account review/merge workflow with verified identity proof.

## Release caution

The migration and features must pass CI and operational review before integration or deployment. Use synthetic data in demo and automated tests. This feature is not a legal compliance certification and does not make cross-organization clinical records interoperable by itself.
