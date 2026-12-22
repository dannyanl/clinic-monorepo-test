# Phase 35 — Supervised AI assistant

## Scope
- Add an opt-in OpenAI-compatible provider adapter configured only through server environment variables.
- Provide administrative summaries, clinician-facing clinical documentation drafts, and non-executing operational workflow suggestions.
- Keep every generated output as an ephemeral draft: no automatic EHR writes, signatures, orders, prescriptions, diagnoses, triage decisions, or workflow transitions.
- Require clinician review for clinical drafts and preserve source uncertainty; the model is instructed not to infer missing facts or diagnose.
- Reuse existing tenant and role permission checks. Clinical requests must reference a tenant-scoped encounter; doctors may only use their own encounters.
- Write PHI access audit events before sending clinical content to the provider.

## Safe defaults
AI is disabled unless explicitly enabled. Clinical PHI processing is separately disabled unless the clinic explicitly enables it after completing its privacy/security review. The application does not persist prompts or generated outputs. Administrative requests require an explicit confirmation that the submitted content contains no patient-identifiable information.

Environment variables (server-side only):
- `AI_ENABLED=false`
- `AI_ALLOW_PHI=false`
- `AI_API_BASE_URL` — OpenAI-compatible API base URL, e.g. a provider's `/v1` endpoint.
- `AI_API_KEY` — secret; never expose to the browser or commit it.
- `AI_MODEL` — provider model identifier.
- `AI_TIMEOUT_SECONDS=20`

Before enabling clinical PHI processing, the clinic operator must assess applicable law, provider terms, data residency, retention/training controls, access controls, and any required DPA/BAA. The code cannot certify provider compliance. Do not enable PHI transmission merely to make the feature work.

## API
- `GET /api/v1/ai-assistant/status` — safe configuration status, never returns secrets.
- `POST /api/v1/ai-assistant/draft` — creates an ephemeral supervised draft.

## Explicit exclusions
No autonomous clinical decision-making, diagnosis, treatment recommendations, prescribing, coding/billing adjudication, patient risk scoring, or unattended actions. Workflow suggestions are proposals only and cannot send messages, change records, assign staff, change schedules, or alter billing/access. No chat history is stored. No AI provider is enabled by default and no paid service is activated by this phase.

## Validation
Backend tests cover disabled-by-default behavior, authentication, provider configuration gates, and PHI opt-in enforcement. CI must pass on the final branch head before this phase is marked complete.
