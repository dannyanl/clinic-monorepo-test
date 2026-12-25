# Phase 24 — Commercial readiness and launch preparation

Status: IMPLEMENTATION COMPLETE — acceptance criteria passed in CI on the isolated audit branch. External launch blockers and owner decisions remain open. This phase does not authorize a public launch, a merge, a deployment, paid infrastructure or live payment processing.

## 1. Objective and current positioning

Clinix is a B2B SaaS platform for clinic administration and healthcare workflows. The buyer is normally the clinic owner, medical director, operations lead or administrator. The product should be sold as software that coordinates workflows, not as a diagnostic system or a substitute for clinical judgment.

Core product story:
- Coordinate appointments, calendars, waiting lists and doctor schedules.
- Organize patient records, encounters, prescriptions, documents and consent workflows.
- Give clinic administrators, clinicians, reception teams and patients role-appropriate access.
- Track clinic operations and administrative billing.
- Operate multiple clinic workspaces with tenant-scoped access controls.

No clinical outcome, revenue improvement, time-saving percentage, customer count, availability percentage or performance figure may be advertised without measured and approved evidence.

## 2. Product packaging and pricing policy

The product already has a configurable SaaS catalog with Starter, Professional, Business and Enterprise tiers. The public landing page now reads active plan prices, limits and features from the same API catalog used by the product rather than maintaining a second hardcoded set of capacities.

| Tier | Initial catalog capacity | Commercial state |
|---|---|---|
| Starter | 5 staff, 2 doctors, 250 patients, 500 appointments/month | Free by default; registration available only while catalog remains zero-priced |
| Professional | 20 staff, 10 doctors, 2,500 patients, 5,000 appointments/month | Paid price must be configured and approved |
| Business | 100 staff, 50 doctors, 25,000 patients, 50,000 appointments/month | Paid price must be configured and approved |
| Enterprise | Negotiated limits | Individually scoped proposal; no custom domain or priority-support promise until actually available |

These are seeded defaults, not immutable commitments. Public values come from the active catalog. Do not set or advertise a paid price until the owner approves:
- Launch country and currency.
- Monthly and annual amounts, including whether annual billing is discounted.
- Tax/VAT/sales-tax handling and invoice requirements.
- Included staff, doctor, patient and appointment capacity.
- Feature entitlements and overage behavior.
- Cancellation, refunds, proration and failed-payment handling.
- Whether a sales-assisted plan is available and who owns the sales response.

Pricing method to use when preparing a proposal (not an automatic price generator):
1. Calculate expected monthly infrastructure, storage, monitoring, email, support and payment-processing cost per clinic.
2. Add onboarding and customer-success effort, allocated over the expected customer lifetime.
3. Set a target gross margin and a safety buffer for usage growth and currency/payment fees.
4. Compare the resulting price with local alternatives and the customer's expected operational value.
5. Test the price against the actual entitlement limits and the cost of high-volume tenants.
6. Approve a market-specific price list and tax treatment before publishing it.

No prices are invented in this phase. Stripe live mode, production secrets, paid checkout and real charges remain disabled pending explicit authorization and provider acceptance testing.

## 3. Sales motion and qualification

Recommended sales sequence:
1. Identify a clinic or healthcare group and the decision-maker.
2. Qualify country, legal entity, number of locations, staff, doctors, patients and monthly appointments.
3. Understand existing software, migration scope, required workflows, languages, time zones, integrations and hosting/data-residency needs.
4. Run a role-based demonstration using synthetic data only.
5. Complete a security and privacy discovery checklist; do not request patient data.
6. Issue a written proposal with plan, capacity, currency, billing interval, onboarding scope, exclusions, support terms and legal documents.
7. Complete contract and data-processing review before any real patient data is entered.
8. Provision the clinic, enforce administrator MFA, configure roles and run acceptance checks.
9. Train the clinic team, record acceptance and provide support/escalation instructions.

### Qualification record

Capture only business and operational information:
- Legal organization name, country and decision-maker role.
- Clinic/location count and approximate capacity requirements.
- Required languages and time zones.
- Current system and migration scope (never attach sample patient files).
- Required workflows and integrations.
- Data residency, retention and export expectations.
- Security review contact and contractual documents required.
- Billing currency, interval and billing contact.
- Training, onboarding and support expectations.

Never collect patient names, medical record numbers, diagnoses, images, prescriptions, appointment details or any other PHI in lead forms, sales email, chat, demos or CRM notes.

## 4. Demonstration script (25–30 minutes)

1. **Context (3 min):** clinic size, roles and current operational pain points.
2. **Administrator (5 min):** clinic workspace, staff, roles, schedules and service configuration.
3. **Reception (5 min):** patient lookup with synthetic records, appointment creation, calendar and waiting room.
4. **Clinician (5 min):** synthetic patient chart, encounter, prescription, document and consent workflow.
5. **Patient (3 min):** patient portal, appointment and document access.
6. **Operations (3 min):** reports, clinic invoices and usage/plan visibility.
7. **Security and questions (4 min):** tenant boundaries, MFA, audit history, data export and limitations.

Demo acceptance:
- Use two synthetic clinics to demonstrate tenant separation.
- Use clearly synthetic identities and documents; do not import production data.
- Do not use screenshots or recordings that contain real patient data.
- Explain limitations and unimplemented integrations honestly.
- Do not claim regulatory certification, clinical effectiveness or guaranteed uptime.

## 5. Onboarding and customer acceptance

Before activation:
- Confirm contracting entity, clinic identity and country.
- Confirm customer and provider roles for personal/health data.
- Execute approved terms, privacy notice and data-processing agreement; add BAA or local equivalent only where applicable and legally reviewed.
- Confirm hosting region, subprocessors, retention and transfer arrangements.
- Verify clinic administrator email and MFA.
- Configure clinic locations, time zone, language, staff and least-privilege roles.
- Confirm the purchased plan and actual entitlement limits.
- Configure approved email/communication providers and sender identity.
- Define migration scope, data mapping, encrypted transfer, backup, validation and rollback before migrating.
- Test the critical workflows with synthetic records and have the clinic sign off.
- Provide support channel, escalation path and incident contact details.

## 6. Support and incident operations

The in-product support ticket workflow exists, but commercial support coverage and public support identity are not approved. Before offering paid support:
- Assign a named operational owner and backup.
- Publish a verified support contact and operating hours.
- Define severity levels, acknowledgement targets and escalation path. Do not promise an SLA until staffed and approved.
- Establish security incident triage, evidence preservation, customer communication and jurisdiction-specific notification decisions.
- Prohibit PHI in ordinary support tickets; request redacted technical details and synthetic reproduction steps.
- Define maintenance communication, service status updates and customer offboarding/data-export handling.

Suggested internal severity model (targets remain unset until staffing approval):
- SEV-1: suspected cross-tenant access, PHI exposure, destructive data loss or broad service outage.
- SEV-2: core clinic workflows unavailable for multiple users or tenants.
- SEV-3: limited feature degradation with a workaround.
- SEV-4: how-to questions and cosmetic issues.

## 7. Public website and legal publication safeguards

Implemented in this phase:
- The public plan cards load active catalog values from `GET /billing/plans`; stale hardcoded prices and capacities are no longer presented as live plan terms.
- If the catalog cannot be reached, the page says plan information is unavailable and pauses Starter registration instead of silently displaying stale limits.
- Every Starter registration CTA is gated by the live Starter plan being active and zero-priced; unknown catalog feature codes are not advertised as capabilities.
- Paid-plan enrollment remains unavailable because no verified sales channel is published.
- The static privacy and terms routes no longer publish invented company names, email addresses, jurisdiction-specific retention periods, legal conclusions or unsupported HIPAA/GDPR claims.
- Those routes explicitly state that the documents are pending approval and are not contracts or privacy notices.
- The footer no longer presents an unverified corporate legal name.

Before launch, replace the pre-launch notices with reviewed and versioned documents. Confirm the actual legal operator, registered address, contracting entity, privacy contact, DPO requirement, controller/processor or covered-entity/business-associate roles, subprocessors, data flows, retention schedule, patient rights, breach obligations, international transfer terms, taxes, refunds, cancellation and governing law.

The compliance readiness matrix remains a checklist, not a compliance certification. Do not claim HIPAA compliance, GDPR certification, SOC 2 or ISO 27001 without the required legal and independent evidence.

## 8. Launch blockers and evidence register

| Gate | Current evidence | Required before a real customer launch |
|---|---|---|
| Product workflows | Automated tests and CI workflows exist | Manual acceptance by clinic roles with synthetic data |
| Public plan catalog | Active catalog API; landing page reads it | Owner-approved market pricing, capacity and entitlement review |
| SaaS billing | Stripe integration and automated webhook tests | Stripe test-mode end-to-end acceptance, then explicit live-mode approval |
| Legal identity | Not confirmed | Confirm legal operator and contracting entity |
| Privacy and contracts | Static pages are now safely gated | Counsel-reviewed privacy notice, terms, DPA and applicable BAA |
| Sales/support | No verified public sales/support contact | Confirm official contacts, staffing, hours and escalation |
| Medical file storage | Durable private storage remains an infrastructure blocker | Select and validate private durable storage, access controls, backups and restore |
| Shared Redis | Production requires a shared Redis endpoint | Provision only after explicit approval; verify rate limits and cross-instance behavior |
| Hosting and data residency | Deployment architecture is prepared but not launched | Approve countries/regions, vendor terms, secrets and production topology |
| Security assurance | CI security and integration coverage | Independent penetration test, remediation and retest |
| Accessibility and UX | Automated frontend/browser checks | Manual keyboard, screen-reader and real-device acceptance |
| Reliability | Backup/restore drill passes in CI | Production-like restore drill, monitoring, load test, RPO/RTO and incident exercise |
| Market readiness | No launch country approved | Jurisdiction-specific legal, tax, language and support approval |

A green CI run does not close the external gates above.

## 9. Initial go-to-market approach

Keep the first commercial motion narrow:
- Start with one jurisdiction that has been legally reviewed and can be supported operationally.
- Target independent clinics and small-to-medium clinic groups whose workflows fit the implemented product.
- Use founder-led discovery and demonstrations before investing in paid acquisition.
- Publish only verified product capabilities and catalog prices.
- Gather feedback with consent and never use customer names, logos, testimonials or case studies without written authorization.
- Track qualified leads, demos, proposals, activation time, onboarding completion, active clinic usage, support volume, renewal and cancellation using tenant-aggregated metrics only.

Do not launch globally by default. Each country needs its own legal, tax, data-residency, language, payment and support decision.

## 10. Owner decisions required

These are business decisions and cannot be inferred or fabricated by engineering:
1. Confirm the legal operator and country of incorporation.
2. Select the first target launch country and hosting/data-residency region.
3. Approve Starter capacity and decide whether Starter remains free.
4. Approve Professional and Business monthly/annual prices and currencies.
5. Decide whether Enterprise is offered at all and define its actual scope.
6. Confirm official sales, privacy and support contacts.
7. Approve support hours and whether any SLA is offered.
8. Approve customer terms, privacy notice, DPA/BAA and refund/cancellation policy after legal review.
9. Authorize any live Stripe configuration, infrastructure provisioning or paid vendor only as a separate explicit decision.

## 11. Phase 24 acceptance criteria

- Public plan display reflects the active backend catalog and fails safely when unavailable.
- No invented company identity, legal contact, retention promise, compliance certification or contractual commitment is publicly presented.
- Sales and support contact channels are not fabricated.
- Product positioning, sales qualification, demo, onboarding and support runbooks are documented.
- Launch gates identify evidence, owners and unresolved blockers.
- No real patient data is used in demos or tests.
- Frontend typecheck, tests, production build and all repository CI jobs pass on the final commit.
- Branch remains isolated; no merge, deployment, paid infrastructure, plan changes or live payment activation occur without explicit authorization.
