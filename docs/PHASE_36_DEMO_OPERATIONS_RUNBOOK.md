# Clinix — Demo operations runbook

## Objective
Run a safe, repeatable product demonstration for prospective clinics using synthetic data only. This is a demonstration procedure, not a production deployment guide or clinical training protocol.

## Before the demo
- Confirm the environment is explicitly designated as demo/staging and is not connected to a clinic's production database.
- Confirm database and object-storage contents are synthetic. If provenance is uncertain, stop the demo and have the environment owner verify it.
- Confirm TLS and the intended demo domain. Do not expose database, Redis, object-storage administration or internal service ports publicly.
- Confirm no bootstrap/default password remains. Create named, temporary accounts with unique credentials and least privilege.
- Confirm email delivery is pointed to a controlled test inbox or sandbox.
- Keep AI disabled by default. If a non-PHI AI demonstration is approved, use only fabricated text and a provider account approved for the demo; never use real patient data.
- Prepare a reset snapshot or documented reset procedure and verify it does not target any customer or production resource.
- Have a demo operator and a clinical subject-matter expert available to answer workflow questions.

## Suggested 20–30 minute demonstration
1. **Platform and clinic setup:** show tenant separation, clinic settings and high-level administration using a demo administrator.
2. **Team and access:** show staff roles and demonstrate that the current role sees only its permitted sections.
3. **Patient and consultation:** create or open a synthetic patient, schedule/check in, document a consultation and show controlled completion/signature behavior.
4. **Care delivery:** show the relevant surgery, bed/inpatient, emergency/triage and nursing workflows supported in the current build.
5. **Diagnostics:** show laboratory order/sample/result verification and imaging/pathology request-to-report workflows using fabricated results and attachments.
6. **Pharmacy and inventory:** show the pharmacist workflow, stock/lots/expiry and prescription dispensing or point-of-sale flows only where implemented and enabled for the demo jurisdiction.
7. **Oversight:** show audit history, role controls, operational reporting and the supervised AI assistant's disabled-by-default state.
8. **Close:** explain deployment options, onboarding, data migration discovery, support model and the open technical/legal go-live gates.

Do not create fake clinical claims or present synthetic data as real patient outcomes.

## Role validation
For every role shown:
- Sign in with that role's own account; do not demonstrate by switching role labels in one session.
- Verify permitted navigation and actions.
- Attempt at least one forbidden action using a safe synthetic resource and confirm access is denied.
- Verify cross-tenant records are not visible.
- Sign out and revoke temporary access after the event.

The exact role names and permissions must match the current application configuration. Do not promise a role or workflow that has not been verified in the current build.

## Safe demo data
Use clearly fictional names such as Demo Patient 001, non-routable/test contact details and invented clinical values. Avoid realistic government identifiers, real addresses, actual insurance IDs or data copied from clinical records. Attach only fabricated documents with no embedded metadata from real patients.

## Incident or accidental data exposure
1. Stop screen sharing and stop entering data.
2. Do not delete evidence or alter audit logs.
3. Notify the designated security/operations owner immediately.
4. Preserve relevant timestamps and logs while restricting access.
5. Follow the organization's incident-response and notification procedure.
6. Do not resume until the environment and data provenance have been verified.

## After the demo
- Sign out all demo sessions and revoke temporary accounts/tokens.
- Review audit events and application logs for unexpected access or errors.
- Reset synthetic data only through the verified demo reset procedure.
- Record prospect questions, requested integrations, local regulatory needs and workflow gaps without collecting patient data.
- Do not promise a delivery date, certification, integration or feature until it has been assessed and approved.

## Claims policy
Allowed: describe features that are present and demonstrated in the current build, and cite the CI evidence for automated checks.

Not allowed without separate evidence and approval:
- “HIPAA/GDPR compliant” or “certified”;
- “zero risk”, “unhackable” or guaranteed uptime;
- full DICOM/PACS, HL7/FHIR or external device integration;
- autonomous diagnosis, prescribing or clinical decision-making;
- guaranteed clinical outcomes or accuracy;
- production-ready in every country or jurisdiction;
- live payments, insurance reimbursement or integrations not tested in the target environment.
