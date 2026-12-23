# Pharmacy Clinical — Block 6 closeout scope

This block adds operational intelligence, a privacy-minimized pharmacy PHI access audit view, and integration notes.

## Intelligence
- Tenant-scoped stock visibility from recorded batches.
- Expired and 30-day expiry risk quantities, with product-level drill-down.
- OTC receipt totals, returns, and net sales grouped by currency; refunds are included by return date even when the original sale predates the selected period.
- Explicit reporting limitations: no implicit reorder threshold, no certified fiscal invoice claims, and products without batch records are excluded.

## Security and audit
- Dashboard access is limited to existing pharmacy POS read permission (administrator/pharmacist).
- PHI access audit is restricted to clinic administrators.
- Audit results are tenant-scoped and omit patient IDs, free-text purpose, IP addresses, user agents, and clinical payloads.
- The next-expiry date is calculated only from non-expired positive-stock batches; expired stock remains separately counted in total recorded batch quantities.
- A warehouse filter is validated against the authenticated clinic before reporting.
- Audit rows remain read-only; this endpoint does not mutate audit evidence.
- The existing activity and PHI audit persistence remains the source of truth.

## Integration and release gates
- No schema migration is required.
- No automatic deployment is triggered or requested.
- Synthetic test fixtures only.
- Before production use, complete role-by-role acceptance, independent security testing, local regulatory review, fiscal invoicing integration where required, and operational approval.
- This block does not establish HIPAA/GDPR certification or replace a formal compliance assessment.
