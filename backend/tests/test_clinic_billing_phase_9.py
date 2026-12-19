import uuid
from decimal import Decimal

from app.database.database import SessionLocal
from app.models.clinic_billing import ClinicInvoice


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _create_patient(client, token):
    marker = uuid.uuid4().hex[:10]
    email = f"phase9-{marker}@example.com"
    response = client.post("/api/v1/patients/", headers=_headers(token), json={
        "email": email, "full_name": "Phase Nine Patient", "password": "SecurePass123!",
    })
    assert response.status_code == 201, response.text
    return response.json()["id"], email


def _create_invoice(client, token, patient_id, amount="100.00"):
    response = client.post("/api/v1/clinic-invoices", headers=_headers(token), json={
        "patient_id": patient_id, "currency": "usd", "discount_total": "5.00",
        "items": [{"description": "Consultation", "quantity": "1",
                   "unit_price": amount, "tax_rate": "10"}],
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_clinic_invoice_totals_are_server_calculated_and_payment_is_partial(client, admin_token):
    patient_id, _ = _create_patient(client, admin_token)
    invoice = _create_invoice(client, admin_token, patient_id, "100.00")
    assert invoice["currency"] == "USD"
    assert Decimal(invoice["subtotal"]) == Decimal("100.00")
    assert Decimal(invoice["tax_total"]) == Decimal("10.00")
    assert Decimal(invoice["total"]) == Decimal("105.00")
    pdf = client.get(f"/api/v1/clinic-invoices/{invoice['id']}/pdf", headers=_headers(admin_token))
    assert pdf.status_code == 200, pdf.text
    assert pdf.headers["content-type"].startswith("application/pdf")
    assert pdf.content.startswith(b"%PDF")

    paid = client.post(f"/api/v1/clinic-invoices/{invoice['id']}/payments",
                       headers=_headers(admin_token), json={"amount": "45.00", "method": "cash"})
    assert paid.status_code == 201, paid.text
    assert paid.json()["status"] == "partially_paid"
    assert Decimal(paid.json()["balance_due"]) == Decimal("60.00")
    overpay = client.post(f"/api/v1/clinic-invoices/{invoice['id']}/payments",
                          headers=_headers(admin_token), json={"amount": "60.01", "method": "cash"})
    assert overpay.status_code == 409


def test_insurance_claim_lifecycle_posts_approved_amount_as_invoice_payment(client, admin_token):
    patient_id, email = _create_patient(client, admin_token)
    provider = client.post("/api/v1/insurance/providers", headers=_headers(admin_token),
                           json={"name": f"Phase9 Payer {uuid.uuid4().hex[:8]}"})
    assert provider.status_code == 201, provider.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "SecurePass123!"})
    assert login.status_code == 200, login.text
    patient_token = login.json()["access_token"]
    coverage = client.post("/api/v1/insurance/me", headers=_headers(patient_token), json={
        "provider_id": provider.json()["id"], "membership_number": "MEM-901", "plan": "Gold",
    })
    assert coverage.status_code == 201, coverage.text

    invoice = _create_invoice(client, admin_token, patient_id, "100.00")
    claim = client.post(f"/api/v1/clinic-invoices/{invoice['id']}/claims",
                        headers=_headers(admin_token), json={
        "patient_insurance_id": coverage.json()["id"],
        "claim_number": f"CLM-{uuid.uuid4().hex[:8]}", "amount_claimed": "50.00",
    })
    assert claim.status_code == 201, claim.text
    claim_id = claim.json()["id"]
    submitted = client.patch(f"/api/v1/clinic-invoices/claims/{claim_id}",
                             headers=_headers(admin_token), json={
        "status": "submitted", "amount_approved": "0",
    })
    assert submitted.status_code == 200, submitted.text
    accepted = client.patch(f"/api/v1/clinic-invoices/claims/{claim_id}",
                            headers=_headers(admin_token), json={
        "status": "accepted", "amount_approved": "40.00",
    })
    assert accepted.status_code == 200, accepted.text
    paid = client.patch(f"/api/v1/clinic-invoices/claims/{claim_id}",
                        headers=_headers(admin_token), json={
        "status": "paid", "amount_approved": "40.00", "payer_reference": "EOB-901",
    })
    assert paid.status_code == 200, paid.text
    detail = client.get(f"/api/v1/clinic-invoices/{invoice['id']}", headers=_headers(admin_token))
    assert Decimal(detail.json()["amount_paid"]) == Decimal("40.00")
    assert detail.json()["status"] == "partially_paid"
    remaining_claim = client.post(
        f"/api/v1/clinic-invoices/{invoice['id']}/claims",
        headers=_headers(admin_token),
        json={
            "patient_insurance_id": coverage.json()["id"],
            "claim_number": f"CLM-{uuid.uuid4().hex[:8]}",
            "amount_claimed": "60.00",
        },
    )
    assert remaining_claim.status_code == 201, remaining_claim.text


def test_fhir_r4_metadata_and_patient_bundle(client, admin_token):
    patient_id, _ = _create_patient(client, admin_token)
    metadata = client.get("/api/v1/integrations/fhir/metadata")
    assert metadata.status_code == 200
    assert metadata.json()["fhirVersion"] == "4.0.1"
    bundle = client.get(f"/api/v1/integrations/fhir/Bundle?patient_id={patient_id}",
                        headers=_headers(admin_token))
    assert bundle.status_code == 200, bundle.text
    assert bundle.json()["resourceType"] == "Bundle"
    assert bundle.json()["entry"][0]["resource"]["resourceType"] == "Patient"
    for entry in bundle.json()["entry"]:
        assert entry["fullUrl"].startswith("urn:uuid:")
        uuid.UUID(entry["fullUrl"].split(":")[-1])


def test_invoice_can_only_be_voided_before_payments_or_claims(client, admin_token):
    patient_id, _ = _create_patient(client, admin_token)
    invoice = _create_invoice(client, admin_token, patient_id)
    voided = client.post(f"/api/v1/clinic-invoices/{invoice['id']}/void",
                         headers=_headers(admin_token))
    assert voided.status_code == 200, voided.text
    assert voided.json()["status"] == "void"
    refused = client.post(f"/api/v1/clinic-invoices/{invoice['id']}/payments",
                          headers=_headers(admin_token), json={"amount": "1", "method": "cash"})
    assert refused.status_code == 409


def test_invoice_model_is_registered():
    db = SessionLocal()
    try:
        assert db.query(ClinicInvoice).count() >= 0
    finally:
        db.close()

def test_patient_fhir_export_is_limited_to_own_profile(client, admin_token):
    own_id, own_email = _create_patient(client, admin_token)
    other_id, _ = _create_patient(client, admin_token)
    login = client.post("/api/v1/auth/login", json={
        "email": own_email, "password": "SecurePass123!",
    })
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    own = client.get(f"/api/v1/integrations/fhir/Bundle?patient_id={own_id}",
                     headers=_headers(token))
    assert own.status_code == 200, own.text
    other = client.get(f"/api/v1/integrations/fhir/Bundle?patient_id={other_id}",
                       headers=_headers(token))
    assert other.status_code == 403


def test_voided_invoice_rejects_new_insurance_claim(client, admin_token):
    patient_id, email = _create_patient(client, admin_token)
    provider = client.post("/api/v1/insurance/providers", headers=_headers(admin_token),
                           json={"name": f"Phase9 Void Payer {uuid.uuid4().hex[:8]}"})
    assert provider.status_code == 201, provider.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "SecurePass123!"})
    assert login.status_code == 200, login.text
    coverage = client.post("/api/v1/insurance/me", headers=_headers(login.json()["access_token"]), json={
        "provider_id": provider.json()["id"], "membership_number": "MEM-VOID", "plan": "Gold",
    })
    assert coverage.status_code == 201, coverage.text
    invoice = _create_invoice(client, admin_token, patient_id)
    voided = client.post(f"/api/v1/clinic-invoices/{invoice['id']}/void",
                         headers=_headers(admin_token))
    assert voided.status_code == 200, voided.text
    claim = client.post(f"/api/v1/clinic-invoices/{invoice['id']}/claims",
                        headers=_headers(admin_token), json={
        "patient_insurance_id": coverage.json()["id"],
        "claim_number": f"CLM-{uuid.uuid4().hex[:8]}", "amount_claimed": "10.00",
    })
    assert claim.status_code == 409


def test_invoice_payment_rejects_subcent_amount(client, admin_token):
    patient_id, _ = _create_patient(client, admin_token)
    invoice = _create_invoice(client, admin_token, patient_id)
    response = client.post(f"/api/v1/clinic-invoices/{invoice['id']}/payments",
                           headers=_headers(admin_token),
                           json={"amount": "0.001", "method": "cash"})
    assert response.status_code == 422


def test_insurance_claim_rejects_subcent_amount(client, admin_token):
    patient_id, email = _create_patient(client, admin_token)
    provider = client.post("/api/v1/insurance/providers", headers=_headers(admin_token),
                           json={"name": f"Phase9 Precision Payer {uuid.uuid4().hex[:8]}"})
    assert provider.status_code == 201, provider.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "SecurePass123!"})
    assert login.status_code == 200, login.text
    coverage = client.post("/api/v1/insurance/me", headers=_headers(login.json()["access_token"]), json={
        "provider_id": provider.json()["id"], "membership_number": "MEM-PREC", "plan": "Gold",
    })
    assert coverage.status_code == 201, coverage.text
    invoice = _create_invoice(client, admin_token, patient_id)
    response = client.post(f"/api/v1/clinic-invoices/{invoice['id']}/claims",
                           headers=_headers(admin_token), json={
        "patient_insurance_id": coverage.json()["id"],
        "claim_number": f"CLM-{uuid.uuid4().hex[:8]}", "amount_claimed": "10.001",
    })
    assert response.status_code == 422
