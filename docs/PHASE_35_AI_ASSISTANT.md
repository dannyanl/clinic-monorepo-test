# Phase 35 — Supervised AI assistant

## Scope
- Add an opt-in OpenAI-compatible provider adapter configured only through server environment variables.
- Provide administrative summaries and non-executing operational workflow suggestions, plus clinical documentation drafts only when separately approved by both server policy and the individual clinic.
- Clinical source content is loaded server-side from the authorized, tenant-scoped encounter. The browser cannot inject or substitute clinical source text.
- Doctors may only summarize their own encounters. Other clinical roles remain constrained by their role permission and active tenant.
- A durable PHI audit event must commit before any clinical content is transmitted to the provider.
- Every output is an ephemeral draft: no automatic EHR writes, signatures, orders, prescriptions, diagnoses, triage decisions, or workflow transitions.

## Safe defaults
- The global AI provider switch is off by default.
- Clinical PHI processing requires both the server-side master switch `AI_ALLOW_PHI=true` and the clinic-specific `tenants.ai_phi_enabled=true` flag. The tenant flag is added by migration `0049_tenant_ai_phi_optin` and defaults to false for every clinic.
- Administrative requests require an explicit confirmation that submitted content contains no patient-identifiable information.
- Prompts and generated outputs are not persisted by Clinix.

Environment variables (server-side only):
- `AI_ENABLED=false`
- `AI_ALLOW_PHI=false`
- `AI_API_BASE_URL`
- `AI_API_KEY` — secret; never expose to the browser or commit it.
- `AI_MODEL`
- `AI_TIMEOUT_SECONDS=20`

Before enabling clinical PHI processing, the clinic operator must assess applicable law, provider terms, data residency, retention/training controls, access controls, and any required DPA/BAA. The code cannot certify provider compliance. The global switch and clinic flag are independent gates; neither alone is sufficient.

## API
- `GET /api/v1/ai-assistant/status` — safe configuration status, never returns secrets.
- `POST /api/v1/ai-assistant/draft` — creates an ephemeral supervised draft.

## Explicit exclusions
No autonomous clinical decision-making, diagnosis, treatment recommendations, prescribing, coding/billing adjudication, patient risk scoring, or unattended actions. Workflow suggestions are proposals only and cannot send messages, change records, assign staff, change schedules, or alter billing/access. No chat history is stored. No AI provider is enabled by default and no paid service is activated by this phase.

## Validation
CI must pass on the final branch head before this phase is marked complete. Automated tests cover disabled-by-default behavior, authentication, provider configuration gates, clinic-specific PHI opt-in, browser-supplied PHI rejection, and ephemeral drafts.
