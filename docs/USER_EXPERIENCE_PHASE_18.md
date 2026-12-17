# Phase 18 — Visual QA, responsive behavior and accessibility review

Status: CLOSED — automated technical validation passed; manual visual acceptance remains a pre-launch limitation.

## Scope

Review the public and authenticated frontend for layout consistency, small-screen usability, localization, keyboard operation, accessible naming, focus behavior, and visible loading/error/empty states. This phase does not change clinical rules, permissions, backend data contracts, billing, or infrastructure.

## Source-level finding and correction

The primary application navigation contained three Spanish phrases directly in its translation-key field:
- Support
- Patient health
- Patient documents

Because the navigation always resolves labels through the i18n dictionary, those literal phrases were treated as missing translation keys and rendered as raw fallback strings in English, French and Portuguese.

Correction:
- Replaced the three literal values with stable keys: `nav.support`, `nav.my_health`, and `nav.my_documents`.
- Added translations in English, Spanish, French and Portuguese.
- Added a frontend test asserting that all three keys are present and translated in all four supported dictionaries.

## Existing automated accessibility foundations

Phase 17 already added:
- Skip-to-content link and visible keyboard focus styles.
- Accessible names for primary navigation and mobile navigation controls.
- Mobile navigation Escape handling, focus management and background scroll lock.
- Modal dialog semantics, focus trap, Escape handling and focus restoration.
- Keyboard-operable administration tabs.
- Reduced-motion support and accessible loading status.

Phase 18 verifies and extends these foundations; it does not claim a formal WCAG audit.

## Manual visual acceptance — outstanding limitation

The following checks were not performed as part of this technical closure. They remain required before a production launch or use with real patient data:

- [ ] Mobile viewport: 320, 360, 390 and 430 CSS px; no horizontal page overflow.
- [ ] Tablet viewport: portrait and landscape layouts.
- [ ] Desktop viewport: 1280 px and wider.
- [ ] Public landing, login, registration, password recovery and verification pages.
- [ ] Authenticated dashboard for patient, doctor, receptionist, clinic admin and superadmin roles.
- [ ] Appointment booking, calendar, patient list/detail, clinical record and documents.
- [ ] Clinic invoices, payments, reports, administration and superadmin console.
- [ ] Sidebar/menu behavior, account menu, modal focus, keyboard-only navigation and Escape behavior.
- [ ] English, Spanish, Portuguese and French navigation and critical user journeys.
- [ ] Loading, empty, validation, API failure and success states.
- [ ] Browser console and failed network requests reviewed for each critical journey.

Use synthetic data only. Do not use real patient records or credentials in screenshots, recordings, browser traces or test artifacts.

## Verification evidence and boundaries

Final code commit tested: `49f378f48180415202561d185910a17fa444cb67`.

GitHub Actions run #840 (`49942733228`) completed successfully on that exact commit. All seven jobs passed: `backend-tests`, `postgres-2fa-integration`, `clinical-workflow-postgres`, `frontend-checks`, `browser-smoke`, `docker-build`, and `backup-restore-drill`. Frontend checks include the configured type/test/build pipeline. Browser smoke includes responsive overflow checks at 320, 360, 390, 430, 768 and 1280 px, mobile navigation open/close, Escape, focus restoration and scroll-lock restoration, plus login/onboarding/protected billing coverage.

Automated CI cannot establish that every page visually renders correctly on actual devices or across all roles. The manual checklist below remains outstanding; therefore this is a technical closure, not a claim of full visual acceptance or formal WCAG conformance.

No Render or Neon changes, no production deployment, no merge to `main`, no paid services, and no real patient data are part of this phase.

## Closure decision

The automated technical scope is closed based on the successful CI run above. The remaining manual visual/device checklist is explicitly carried forward as a launch gate and must be completed before production launch. No formal WCAG audit or certification is claimed.

No Render or Neon changes, no production deployment, no merge to `main`, no paid services, and no real patient data were used.
