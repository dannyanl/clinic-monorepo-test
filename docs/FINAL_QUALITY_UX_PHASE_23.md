# Phase 23 — Final quality, UX and integrated validation

Status: CLOSED TECHNICALLY — implementation reviewed; latest pull-request CI run #1079 passed all 7 jobs. Manual visual/device and assistive-technology acceptance remains a pre-launch gate.

## Scope

Perform a final quality pass over the user-facing application and strengthen integrated acceptance checks without changing clinical business rules, data contracts, subscription logic or infrastructure.

## Findings and corrections

### Locale and accessibility metadata

The locale store updated the document `lang` attribute when a user manually changed language, but the persisted language restored by Zustand hydration did not update the document metadata. This could leave screen readers and browser language detection using a language different from the visible interface after reload.

Correction:
- Synchronize `document.documentElement.lang` after persisted locale hydration.
- Keep the existing immediate update when the user changes language.
- Add regression tests for explicit locale changes and persisted locale restoration.

### Error recovery and sensitive information

The global React error boundary already displayed a generic recovery message. Added a regression test to ensure a thrown error containing sensitive patient-like text is not rendered into the user-facing fallback, and that the two recovery actions remain discoverable by accessible button names.

### Integrated browser acceptance

Strengthened the existing Playwright smoke workflow:
- Verify that an unauthenticated visitor requesting a protected dashboard route is redirected to sign-in.
- Replace the fixed post-login sleep with a bounded route-navigation assertion.
- Explicitly navigate to the dashboard before checking its responsive layout.
- Fail the browser acceptance job when API responses include server errors (HTTP 5xx).
- Retain responsive overflow checks at 320, 360, 390, 430, 768 and 1280 CSS px, mobile navigation Escape behavior, focus restoration and scroll-lock restoration, plus login/onboarding and clinic invoice coverage.

## Test coverage added

- `frontend/src/test/i18n-document-lang.test.ts`
- `frontend/src/test/ErrorBoundary.test.tsx`

Existing frontend typecheck, unit tests, production build, backend tests, PostgreSQL integration, Docker stack smoke, backup/restore drill and browser acceptance remain in the CI pipeline.

## Manual acceptance still required

Automated checks are not a substitute for human visual and assistive-technology review. Before production launch, complete a manual pass using synthetic data only:

- [ ] Validate public landing, registration, login, password recovery and verification pages.
- [ ] Validate patient, doctor, receptionist, clinic-admin and platform-admin journeys with role-appropriate test accounts.
- [ ] Review appointment booking, calendar, patient directory/detail, medical records, documents, consents and support.
- [ ] Review billing, payments, reports, clinic administration and superadmin workflows.
- [ ] Check mobile/tablet/desktop layouts on real supported browsers and devices.
- [ ] Check keyboard-only navigation, screen-reader labels, focus order, modal behavior and reduced motion.
- [ ] Check all four supported locales (English, Spanish, Portuguese and French), including long labels.
- [ ] Inspect loading, empty, validation, success and API-failure states.
- [ ] Review browser console and network failures during the critical journeys.

Do not place real patient information, credentials, tokens or PHI in screenshots, recordings, browser traces or test artifacts. This phase does not claim formal WCAG conformance or regulatory certification.

## Boundaries

- No production deployment or infrastructure changes.
- No merge to `main`.
- No paid services, plan changes or new paid dependencies.
- No real patient data.
- Existing Phase 22 production blockers (shared Redis and durable private medical-file storage) remain separate launch gates.

## Closure criteria

Closure record:
- Pull-request CI run #1079 for commit `b47d71ef2869032631f8ec9ece24b4c323c43c9b`: all 7 jobs passed (`backend-tests`, `frontend-checks`, `docker-build`, `postgres-2fa-integration`, `clinical-workflow-postgres`, `backup-restore-drill`, `browser-smoke`).
- Reviewed the locale hydration synchronization, regression tests, error-boundary fallback test, modal accessibility tests and Playwright smoke changes.
- No blocking defect found in the Phase 23 changes.
- Manual visual/device and assistive-technology acceptance remains outstanding and is a required pre-launch gate; CI does not certify it.
