# Phase 18 — Visual QA, responsive behavior and accessibility review

Status: IN PROGRESS. Source-level fixes and automated checks are being added. Manual visual acceptance on real browsers and representative devices remains outstanding.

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

## Required manual acceptance checklist

The following checks require a running application and actual browser/device rendering. They must be recorded before phase closure:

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

## Verification boundaries

Automated CI can validate types, unit tests, build, API acceptance and the existing Playwright smoke. It cannot establish that every page visually renders correctly at all breakpoints. The existing browser smoke covers login, onboarding and a protected billing route; it is not a complete role-by-role visual audit.

No Render or Neon changes, no production deployment, no merge to `main`, no paid services, and no real patient data are part of this phase.

## Closure criteria

Close this phase only after:
1. The frontend typecheck, unit tests and production build pass on the final branch HEAD.
2. Browser tests cover the agreed critical journeys and responsive breakpoints where automation is available.
3. The manual checklist above is completed or any remaining limitations are explicitly approved and documented.
4. No unresolved high-severity UX or accessibility defects remain.
