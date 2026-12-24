# Patient identity — Block 3: network administration and grant governance

## Scope
This block adds an operational, superadmin-controlled interface for assigning and revoking explicit source-review permissions used by cross-network clinical record transfers.

## Grant scopes
- Network grant: authorizes the named administrator to review transfer requests originating from any active clinic in that exact network.
- Clinic grant: authorizes the named administrator to review requests originating only from that exact clinic. It never expands to sibling clinics.
- Exactly one scope is required per grant.
- The target account must exist, be active, not blocked or deleted, and have the administrator or superadministrator role.
- Platform superadmins do not receive implicit access to source clinical records; they still need an explicit grant.

## Operations
Superadmin console → **Permisos de red**:
- search eligible administrator accounts by name or email;
- list grants and their scope with bounded pagination;
- grant network-wide or exact-clinic review access;
- revoke an active grant;
- reactivate a previously revoked grant by submitting the same user and scope.

API:
- GET /api/v1/patient-record-transfers/admin/users?search=... (eligible administrator lookup)
- GET /api/v1/patient-record-transfers/admin/grants?offset=0&limit=25
- POST /api/v1/patient-record-transfers/admin/grants
- DELETE /api/v1/patient-record-transfers/admin/grants/{grant_id}

All grant mutations are written to the activity audit log with distinct created, reactivated, and revoked actions. Concurrent duplicate submissions return HTTP 409. The uniqueness migration checks for pre-existing duplicate rows and aborts without modifying data if any are found. Revocation is soft: the grant row is retained for traceability. Partial unique indexes ensure one row per user and exact scope, including when the scope column not used by that row is NULL.

## Security boundaries
- Only platform superadmins can manage grants.
- Clinic administrators cannot self-assign source review rights.
- A grant permits source-side transfer review only; it does not grant general access to the source clinic's medical records.
- Destination clinical import visibility remains subject to active patient membership and the destination-side care relationship checks.
- Grant creation/revocation does not transfer data or alter patient memberships.
- A grant for one clinic does not imply access to any other clinic.

## Validation
- API tests cover superadmin-only management, invalid scope rejection, non-administrator rejection, duplicate prevention, listing, revocation/reactivation audit events, bounded candidate search, and paginated grant listing.
- Existing transfer tests cover exact-clinic grant behavior and transfer authorization.
- Synthetic data only. CI is required on the final PR head before integration.

## Remaining limitations
- This block manages source-review grants; it does not create staff accounts. User accounts must already exist and are selected through a restricted name/email search; only active, unblocked, non-deleted admin/superadmin accounts are returned.
- Binary medical attachments are still not transferred.
- Imported records remain in the provenance-bearing archive and are not automatically inserted into native clinical modules.
- No HIPAA/GDPR or other legal compliance certification is implied. Legal, clinical, privacy and independent security reviews remain required before real patient data is enabled.
