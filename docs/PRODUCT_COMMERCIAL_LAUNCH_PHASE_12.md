# Phase 12 — Product commercialization and global launch readiness

Status: implementation completed on the isolated audit branch; public commercial launch remains gated on owner decisions and legal/provider readiness. This document is an operational product specification, not evidence of a public launch.

## 1. Product positioning

**Product category:** B2B SaaS clinic and healthcare operations platform.

**Primary buyers:** owners, medical directors, clinic administrators and healthcare groups.

**Core value proposition:** coordinate appointments, clinical records, patient services, clinic administration and operational visibility in one multi-tenant platform.

**Core workflows already represented in the product:**
- Clinic registration, onboarding and organization-level workspaces.
- Role-aware access for clinic administrators, clinicians, reception teams and patients.
- Appointment scheduling, calendars, waiting room and doctor schedules.
- Patient records, structured vital signs, prescriptions, documents and consent workflows.
- Patient portal and document access.
- Operational automation and communication workflows.
- Clinic billing, insurance claim workflows and FHIR R4 export.
- Executive reporting and platform-level subscription administration.

Position Clinix as workflow and operations software. Do not describe it as an autonomous diagnostic system or claim clinical outcomes that have not been measured.

## 2. Subscription model and price publication

The platform uses a separate SaaS subscription domain. It must remain separate from payments that clinics collect for appointments or medical services.

Initial seeded catalog defaults:

| Plan | Default capacity | Public price status |
|---|---|---|
| Starter | 5 staff, 2 doctors, 250 patients, 500 appointments/month | Free |
| Professional | 20 staff, 10 doctors, 2,500 patients, 5,000 appointments/month | Not configured |
| Business | 100 staff, 50 doctors, 25,000 patients, 50,000 appointments/month | Not configured |
| Enterprise | Negotiated capacity | Custom quote |

The platform administrator can change limits, features, currency and prices. The website must not hardcode paid prices. Paid online checkout must remain unavailable while the monthly or annual price is null. Before publication:
1. Approve the price, currency and tax treatment for each target market.
2. Configure monthly and annual amounts in the platform administration console.
3. Verify Stripe account ownership, SaaS webhook secret, webhook event subscriptions and return URLs.
4. Complete successful, failed, expired and duplicate webhook tests.
5. Verify cancellation, invoice history, plan changes and entitlement enforcement.
6. Publish only the prices and entitlements that match the live catalog.

Do not promise free trials, no-card trials, discounts, refunds, SLAs or included services unless the commercial owner has approved and implemented them.

## 3. Website and conversion flow

The public website should explain:
- Who the product serves.
- The clinical and administrative workflows supported.
- How tenant isolation and role-aware access work at a high level.
- The four plan tiers and their current default capacities.
- How to create a Starter account or request a sales demonstration.

The website must not display fabricated clinic counts, appointment volumes, uptime, latency, customer logos, testimonials, case studies or outcome statistics. Use customer proof only after written permission and verifiable evidence.

Lead flow:
1. Visitor reviews product and plan information.
2. Visitor can create a Starter account. Paid-plan sales inquiries and product demonstrations remain disabled until an official sales contact is confirmed and published.
3. Sales qualifies organization size, locations, workflows, migration needs, target country, language, hosting/data-residency requirements and integrations.
4. A product walkthrough uses synthetic demo data only.
5. Commercial proposal identifies plan, capacity, currency, billing interval, onboarding scope, support terms, taxes and data-processing responsibilities.
6. Clinic completes registration and email verification, onboarding and administrator security setup.
7. Customer acceptance and support handoff are recorded.

## 4. Sales qualification checklist

Before issuing a proposal, record:
- Legal organization name and country of operation.
- Number of clinics/locations and expected staff, doctors, patients and monthly appointments.
- Required languages and time zones.
- Current system and data migration scope.
- Required clinical workflows and external integrations.
- Hosting region, data residency and retention expectations.
- Security questionnaire, privacy terms and required contractual documents.
- Billing currency, monthly/annual preference and authorized billing contact.
- Training, onboarding and support expectations.

Do not collect patient data or protected health information in sales forms, email inquiries, demo environments or qualification notes. No sales email address or demo-request channel is currently published; do not use placeholder domains or unverified inboxes.

## 5. Demonstration and onboarding standard

Demo environment:
- Use synthetic patients, doctors, appointments and documents.
- Never copy production records into a demo.
- Prepare role-specific walkthroughs for administrator, doctor, receptionist and patient.
- Demonstrate tenant boundaries using separate synthetic clinics.
- Show appointment-to-encounter workflow, document/consent handling, reporting and subscription administration.
- Label screenshots and sample data as illustrative.

Customer onboarding:
1. Confirm organization identity, country, data controller/processor roles and contract.
2. Create clinic and primary location through the supported onboarding flow.
3. Verify administrator email and enforce strong authentication/2FA.
4. Configure roles, clinic locations, languages, time zone and appointment settings.
5. Configure approved communication providers and sender identities.
6. Configure the approved plan, limits, billing interval and payment provider.
7. Migrate only after a written scope, data mapping, backup, validation and rollback plan.
8. Train staff and verify access by role.
9. Obtain customer acceptance and establish support/escalation contacts.

## 6. Global launch gates

A market is not launch-ready until all applicable items are evidenced:
- Local legal entity/contracting approach and tax treatment reviewed.
- Privacy notice, terms, data-processing agreement and subprocessor list reviewed for the market.
- Controller/processor responsibilities and international transfer mechanisms documented.
- Data residency, retention, deletion, access and export procedures agreed.
- Applicable health-data laws and security obligations assessed by qualified counsel.
- Payment methods, currency, invoices and refund/cancellation terms validated.
- Local language, date/time, number and address formats tested.
- Support coverage, escalation path and incident communication process staffed.
- Backup/restore, monitoring, load and disaster recovery evidence retained.
- Security testing and customer acceptance criteria completed.

Do not market Clinix as HIPAA compliant, GDPR certified, SOC 2 certified or ISO 27001 certified unless the specific legal/assurance status has been independently established and approved for publication. Technical safeguards can support compliance but are not certification.

## 7. Claims and proof policy

Allowed only when supported by the implementation and current evidence:
- Multi-tenant clinic workspaces and role-based permissions.
- Appointment, patient record, document and consent workflows.
- Two-factor authentication and PHI access auditing.
- Configurable subscription plans and monthly/annual billing architecture.
- Four supported application languages (English, Spanish, Portuguese and French), subject to translation QA.

Do not claim:
- Customer counts, growth, savings, uptime, latency or clinical outcomes without measured evidence.
- Third-party certifications or regulatory approval without valid evidence.
- Integrations that are not implemented, contracted and tested.
- Automatic compliance merely because security features exist.
- AI diagnosis or treatment recommendations.

## 8. Launch metrics

Establish a baseline before setting targets. Track with privacy-preserving, tenant-aggregated metrics:
- Qualified leads and demo-to-proposal conversion.
- Proposal-to-paid-clinic conversion.
- Time from signed agreement to clinic activation.
- Onboarding completion and staff activation.
- Weekly active clinics and active users.
- Appointment workflow completion and support volume.
- Subscription renewal, cancellation and failed-payment rates.
- Incident response and service availability from measured monitoring.

Do not expose patient-level or identifiable clinical information in marketing analytics.

## 9. Phase 12 acceptance criteria

- Public landing page accurately describes implemented capabilities.
- No fabricated metrics, testimonials, customer references or unsupported compliance claims.
- Paid plan prices are not invented or hardcoded; checkout remains disabled until prices are configured.
- Starter registration is available. Paid-plan sales and demo requests remain visibly gated until the owner confirms an official contact channel; demo environments must use synthetic data.
- Product, pricing, sales qualification and onboarding documentation are present.
- Global launch gates and claims policy are documented.
- Frontend typecheck, tests and production build pass in CI.
- PR remains open and Draft; no merge, production deployment or change to `main` without explicit authorization.

## 10. Remaining owner decisions before public launch

- Approve final monthly and annual price points and currencies by market.
- Confirm the legal contracting entity and official sales/support contacts before enabling inquiries.
- Approve target launch countries and data-hosting regions.
- Complete legal review of customer terms, privacy and data-processing agreements.
- Approve support hours, service commitments and any SLA.
- Provide authorized customer references or case studies if available.
- Confirm actual Stripe live-mode configuration and execute end-to-end billing acceptance.


## 11. Public marketing safeguards applied during final review

- Removed the unverified `hello@clinix.app` mailto destination from every marketing CTA.
- Removed testimonial and compliance navigation anchors that did not map to real landing-page sections.
- Footer now points to the actual security section and does not advertise unapproved static legal pages as final customer terms.
- Removed custom domains and priority support from the Enterprise feature list because availability and delivery commitments were not evidenced.
- Paid plan cards clearly state that sales contact is not yet published; only Starter self-registration is actionable.
- The public site remains informational and is not represented as a global launch. Legal terms, privacy notices, sales identity, pricing, payment provider live mode, support and jurisdiction decisions remain explicit launch gates.
