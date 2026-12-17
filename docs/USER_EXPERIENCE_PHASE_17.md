# Phase 17 — Professional user experience

## Scope

Improve the consistency, accessibility, and small-screen usability of the application shell and shared interaction patterns without changing clinical workflows, permissions, or backend behavior.

## Implemented

- Added a keyboard-accessible skip link to the main content.
- Added accessible names and expanded-state relationships to primary navigation, search, account navigation, and the mobile navigation controls.
- The mobile navigation drawer closes with Escape and locks background scrolling while open.
- Modal dialogs now expose dialog semantics, use unique accessible title IDs, close with Escape, trap keyboard focus, lock background scrolling, and restore focus when closed.
- Administration and superadministrator tab navigation now exposes tab/tablist/tabpanel semantics, selected state, roving tab focus, and arrow/Home/End keyboard navigation.
- Added visible keyboard focus indicators, reduced-motion support, smaller mobile card spacing, and 16px mobile form controls to avoid browser zoom on focus.
- Loading indicators announce their status to assistive technology and use the active application language.
- The global error fallback no longer displays raw exception messages to end users.
- Added accessibility-label translations in English, Spanish, French, and Portuguese.
- Added frontend tests for modal semantics, Escape handling, focus restoration, and accessible loading status.

## Scope boundaries

- No backend, database, permission, billing, deployment, or infrastructure changes.
- No Render or Neon changes; no deployment was triggered.
- No paid services or plans were added.
- No real patient data was used.
- This phase improves shared accessibility foundations; it does not claim a formal WCAG audit or certification.
- Full device/browser visual QA remains a manual acceptance activity after the automated CI checks.

## Verification

Automated CI verification is pending for the final phase commit. The phase must not be considered closed until frontend type-check, tests, production build, browser smoke, and the full repository workflow pass.
