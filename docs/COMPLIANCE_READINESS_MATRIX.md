# International compliance readiness matrix

This is an engineering readiness template, not legal advice, certification, or a statement that the product is compliant.

| Domain | Evidence required before launch | Owner |
|---|---|---|
| Roles and accountability | Controller/processor or covered-entity/business-associate role analysis; contracts and responsibility matrix | Legal / privacy |
| Data inventory | PHI/PII data map, purpose, data flow, system of record, retention, residency | Privacy / engineering |
| Vendors | Subprocessor register, security review, DPA/BAA where required, transfer terms | Procurement / legal |
| Identity and access | MFA, least privilege, tenant isolation tests, joiner/mover/leaver evidence, periodic access review | Security |
| Encryption and keys | TLS, storage/database encryption, key custody, rotation and recovery test | Security / operations |
| Audit | Immutable access/change evidence, monitoring, restricted access, retention policy | Security / compliance |
| Patient rights | Verified access/export/correction/deletion workflow with clinical/legal exceptions and audit trail | Product / privacy |
| Retention and legal hold | Per-market retention schedule, legal hold, deletion approvals and evidence | Legal / records |
| Incident response | Severity matrix, escalation contacts, breach assessment and notification playbooks/exercises | Security / privacy |
| Continuity | Tested backup/restore, RPO/RTO, file recovery, outage communications | Operations |
| Workforce | Training, confidentiality commitments, background checks where lawful/required | HR / compliance |
| Security assessment | Independent penetration test, vulnerability management, remediation and retest | Security |
| AI/data transfers | Inventory of models/processors, prohibited PHI flows, DPIA/transfer assessment where required | Privacy / AI governance |

## Jurisdiction gates

### European Economic Area / United Kingdom

Assess GDPR/UK GDPR applicability, special-category health data conditions, controller/processor responsibilities, DPIA, DPA, records of processing, international transfers, data-subject rights, retention, and breach-notification procedures.

### United States

Assess HIPAA applicability for each customer and service relationship. Where the platform is a business associate, obtain required BAAs before handling PHI, complete documented risk analysis and safeguards, validate vendor BAAs, and test contingency/audit/access controls. Also assess state consumer-health and privacy laws.

### Other countries

Do not enable a market based only on this template. Obtain local advice on medical-record rules, data localization, consent, patient access, retention, cybersecurity, and breach notification.

## Approval rule

A market is not marked launch-ready until every applicable row has an evidence link, accountable owner, review date, and approval. Unknown applicability is a blocker for legal review, not an assumed exemption.
