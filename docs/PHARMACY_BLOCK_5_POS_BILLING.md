# Pharmacy Block 5 — Point of sale, cash and billing

## Included
- Tenant-scoped OTC point of sale with product price, currency and clinic-configured tax rate. An administrator must configure the clinic pharmacy jurisdiction, and each OTC product jurisdiction must match it before sale.
- Cash sessions per warehouse and currency, opening float, cash tender reconciliation and counted close.
- Multi-tender manual checkout, internal receipt number, immutable product/price/tax snapshots and stock movements.
- FEFO allocation from non-expired batches with row locks; inventory decrement and sale/payment creation share one transaction.
- Idempotency key for sale submission and tenant-scoped sale history.
- Partial/full return records, line-level returned quantity caps and refund tender audit trail.
- Returned medication is NOT returned to saleable stock. It remains outside the available balance pending a separate quarantine/disposition process.
- Admin/pharmacist-only pharmacy_pos permission resource and frontend POS route.

## API
- GET/POST /api/v1/pharmacy/pos/cash-sessions
- POST /api/v1/pharmacy/pos/cash-sessions/{id}/close
- POST /api/v1/pharmacy/pos/prices/{product_id}
- GET/POST /api/v1/pharmacy/pos/sales
- GET /api/v1/pharmacy/pos/sales/{id}
- POST /api/v1/pharmacy/pos/sales/{id}/returns

## Safety and accounting boundaries
- POS only accepts products explicitly classified otc, with requires_prescription=false and controlled_substance=false. Prescription, hospital-use, controlled and jurisdiction-restricted products are rejected.
- The application stores a clinic-configured tax percentage. It does not determine legal tax rates or replace jurisdiction-specific fiscal compliance.
- The sale number is an internal pharmacy receipt, not a certified electronic tax invoice. No tax-authority integration, fiscal signing, e-invoice submission or external payment gateway capture/refund is included in this block.
- Tender methods are recorded as manual settlement evidence. Card, online and bank transfer settlement must be confirmed in the real provider/bank system outside this demo.
- Return processing records a refund obligation and tender method; it does not initiate a real external refund.
- Returned medicines are never automatically restocked. Local law and clinic policy must govern quarantine, destruction and disposition.
- Use synthetic data only; no real patient data or payment-card data.