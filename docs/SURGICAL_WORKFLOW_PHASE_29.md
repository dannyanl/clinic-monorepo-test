# Phase 29 — Surgical workflow and operating rooms

## Scope
- Surgical cases are attached to an open clinical encounter of type `surgery`; the encounter remains the longitudinal clinical record.
- Tenant-scoped scheduling with operating room, procedure, diagnosis, urgency, planned duration, surgeon, optional anesthetist and clinic location.
- Preoperative assessment with ASA class, fasting, allergy review and identity/site verification.
- Explicit consent confirmation is attributed to the user and timestamp. This is an operational attestation only; it does not replace a jurisdictionally valid signed consent document or the existing consent-signature workflow.
- Anesthesia record, start, incision/closure timestamps, operative findings/report, complications and timestamped event log.
- Materials and traceability fields for lot/serial numbers. This phase records usage; it does not deduct stock or replace inventory issue/return workflows.
- Post-anesthesia recovery assessment and controlled completion requiring discharge readiness.
- PHI access audit, tenant isolation, doctor ownership and role/permission enforcement.

## Lifecycle
`planned → preop_ready → in_progress → recovery → completed`

The API rejects skipping required transitions. Closed surgical cases are not editable through the lifecycle endpoints.

## Safety and limitations
- This is clinical workflow software, not clinical decision support. It does not calculate ASA class, determine anesthesia plans, assess surgical fitness, or decide discharge readiness.
- No real patient data belongs in tests or CI.
- Local legal requirements, signed consent, credential verification, surgical safety checklist policy, blood-product workflows, implants registry, instrument counts, sterilization, pharmacy, inventory accounting and billing integration require jurisdiction- and clinic-specific validation.
- Do not use for live care until a qualified clinical team validates protocols, permissions, training, regulatory obligations, downtime procedures and production deployment.
