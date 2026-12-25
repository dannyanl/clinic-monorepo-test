# SaaS Phase 4 — Plans, subscriptions and billing

Status: implementation prepared on the isolated audit branch; CI verification pending.

## Separation of billing domains

- Existing `payments` remain exclusively associated with medical appointments.
- SaaS recurring billing uses separate plan, subscription, invoice and usage tables.
- SaaS webhook events use a separate provider namespace (`stripe_saas`) to avoid collisions with appointment-payment events.

## Plan catalog and entitlements

- The migration seeds Starter, Professional, Business and Enterprise.
- Starter is free by default. Paid plan prices are intentionally unset until the platform owner configures actual commercial prices.
- Superadmins can create and update plan pricing, limits, features and publication state.
- Clinic limits cover staff, doctors, patients and monthly appointment creation. Monthly appointment usage is counted and metered; telemedicine is feature-gated by the active plan.
- Existing tenants retain their current `Tenant.plan` value; it is used as a compatibility fallback until a SaaS subscription is active.

## Clinic billing API

- `GET /billing/plans` — public active plan catalog.
- `GET /billing/admin/plans` — complete plan catalog for platform superadmins.
- `GET /billing/subscription` — current clinic subscription and plan.
- `GET /billing/usage` — tenant-scoped current usage and limits.
- `GET /billing/invoices` — latest 100 invoices for the authenticated clinic.
- `POST /billing/checkout` — Stripe Checkout subscription session or free-plan assignment.
- `POST /billing/portal` — Stripe customer billing portal.
- `POST /billing/cancel` — schedule cancellation at the end of the paid period.
- `POST /billing/webhook/stripe` — signature-verified, idempotent Stripe subscription and invoice events.
- `POST /billing/admin/plans` and `PATCH /billing/admin/plans/{id}` — superadmin plan management.

## Webhook events

The webhook verifies the Stripe signature before reading the event, stores an idempotency key in the same transaction as state changes, and handles checkout completion, subscription lifecycle changes, paid invoices and failed invoice payments. The subscription is activated by Stripe lifecycle/invoice events rather than by the browser redirect.

## Required provider setup

- Configure `STRIPE_SECRET_KEY` and the dedicated `STRIPE_SAAS_WEBHOOK_SECRET` (keep `STRIPE_WEBHOOK_SECRET` for appointment-payment webhooks).
- Register the endpoint `/api/v1/billing/webhook/stripe` in Stripe.
- Subscribe to `checkout.session.completed`, `checkout.session.expired`, `customer.subscription.created`, `customer.subscription.updated`, `customer.subscription.deleted`, `invoice.finalized`, `invoice.paid`, `invoice.payment_failed` and `invoice.payment_action_required`.
- Configure actual paid plan prices through the superadmin billing API before offering paid checkout.
- Configure the public frontend origin used by the checkout and billing portal return URLs.

## Safety

- No test prices or live payment credentials are committed.
- Unconfigured paid plans cannot be purchased.
- A browser redirect cannot activate a paid subscription.
- Only clinic administrators can access their clinic billing data.
- Platform plan configuration requires superadmin authorization.
- No production deployment or PR merge is performed.
