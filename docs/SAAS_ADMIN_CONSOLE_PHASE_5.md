# SaaS Administration Console — Phase 5

## Scope
The platform superadmin console exposes operational SaaS information separately from clinic administration.

## Delivered
- Tenant overview remains available through the existing superadmin tenant endpoints.
- SaaS overview reports active/trialing/past-due subscriptions, cancellations during the previous 30 days, MRR and estimated ARR, and collected invoices during the previous 30 days.
- Monetary totals are grouped by currency. No implicit currency conversion is performed.
- Paginated subscription, invoice, and usage listings are bounded to 100 rows per request.
- Provider customer/subscription identifiers and clinical records are not exposed by the new read APIs.
- All new endpoints are protected by the platform-level `require_superadmin` dependency.
- The frontend adds a dedicated SaaS control section to the existing superadmin page.

## Financial metric definitions
- MRR: monthly subscription price, or one twelfth of annual subscription price, for subscriptions in active, trialing, or past-due states.
- ARR: MRR multiplied by twelve, grouped by currency.
- Collected in 30 days: invoice amounts recorded as paid in the preceding 30 days, grouped by currency.
- Cancellations: subscriptions with canceled status and a cancellation timestamp in the preceding 30 days.

## Deliberate boundaries
This console does not inspect patient data, medical records, appointment details, or clinical payment records. It does not trigger provider-side billing mutations. Plan price configuration remains in the existing superadmin billing-plan API.
