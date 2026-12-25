# SaaS Phase 3 — Clinic registration and onboarding

Status: implemented on the isolated audit branch; CI run #464 passed all required jobs (backend-tests, postgres-2fa-integration, frontend-checks).

## Registration lifecycle

1. Public clinic registration is opt-in and rate-limited. Enable it with `ALLOW_PUBLIC_CLINIC_REGISTRATION=true` only when the platform is ready to accept signups.
2. The request validates the owner identity, a 12-character minimum password, clinic details, timezone, supported currency/language, and geographic coordinate ranges.
3. A unique clinic slug, tenant, inactive clinic-owner identity, and hashed 24-hour email verification token are created in one database transaction.
4. The clinic is stored as `pending_verification`; its owner is inactive and receives no access token. Pending clinics cannot be resolved through tenant headers or subdomains.
5. Email verification is single-use. It activates the owner and changes only that owner's pending clinic to active.
6. A resend endpoint invalidates previous unused verification tokens and returns the same response for known and unknown addresses to reduce account enumeration.

## Onboarding

- The registration form collects clinic identity and contact/location details plus timezone, default currency, and language.
- After email verification, the owner can sign in.
- New owners are routed to `/onboarding`; existing tenants are marked complete by the migration to avoid disrupting current customers.
- The onboarding API is restricted to the authenticated administrator of their own active tenant.
- The owner confirms clinic details and regional settings; supported values are validated server-side before marking onboarding complete.
- On first completion, the system creates a default primary clinic location if one does not already exist; repeated submissions do not duplicate it.
- On completion the owner is sent to the dashboard.

## API

- `POST /auth/register/admin` — create a pending clinic and owner; returns an acknowledgement, not credentials.
- `POST /auth/email/verify` — consume the one-time verification token and activate the owner/clinic.
- `POST /auth/email/resend` — issue a fresh verification link with a generic response.
- `GET /tenants/onboarding` — retrieve the authenticated clinic's setup state.
- `PUT /tenants/onboarding` — validate and complete the clinic setup.

## Configuration and migration

- Set `ALLOW_PUBLIC_CLINIC_REGISTRATION=true` to enable public clinic registration. It remains disabled by default.
- Configure SMTP and `PUBLIC_FRONTEND_URL` so verification links can be delivered and point to the correct frontend.
- Apply Alembic migration `0028_clinic_onboarding` after `0027_membership_invites`. It widens tenant status to support the pending-verification state and adds `onboarding_completed`, defaulting existing tenants to complete.

## Safety

- No automatic trial/subscription billing is created in this phase; SaaS billing belongs to Phase 4.
- No production deployment or PR merge is performed.
- Existing patient and staff registration flows remain separate from clinic-owner self-registration.
