# Phase 10 — Business intelligence and explainable analytics

- Admin-only, tenant-scoped executive analytics.
- Current and equal-length previous-period appointment comparison.
- Daily trend, completed/cancelled/no-show counts and distinct patients seen.
- Clinical invoice counts and billed/collected amounts grouped by currency.
- Deterministic operational signals for high cancellation/no-show rates, appointment decline and strong completion.
- No patient identifiers, notes, diagnoses or cross-tenant aggregation.
- This is statistical decision support, not clinical AI, diagnosis or treatment recommendation.
- API: GET /api/v1/reports/executive?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD (maximum 366 days).
