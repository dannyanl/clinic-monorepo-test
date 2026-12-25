from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from app.core.security import hash_password
from app.database.database import SessionLocal
from app.models import Doctor, Patient, Specialty, User
from app.models.pharmacy_inventory import PharmacyBatch


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def _clinical_fixture():
    suffix = uuid4().hex[:10]
    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.email == "admin@clinic.app").one()
        specialty = db.query(Specialty).first()
        if not specialty:
            specialty = Specialty(name=f"Pharmacy test {suffix}")
            db.add(specialty)
            db.flush()
        doctor_user = User(
            email=f"rx-doctor-{suffix}@clinic.app", full_name="Synthetic Prescriber",
            hashed_password=hash_password("Doctor!12345"), role="doctor",
            tenant_id=admin.tenant_id, is_active=True, email_verified=True,
        )
        patient_user = User(
            email=f"rx-patient-{suffix}@clinic.app", full_name="Synthetic Patient",
            hashed_password=hash_password("Patient!12345"), role="patient",
            tenant_id=admin.tenant_id, is_active=True, email_verified=True,
        )
        db.add_all([doctor_user, patient_user])
        db.flush()
        doctor = Doctor(user_id=doctor_user.id, tenant_id=admin.tenant_id,
                        specialty_id=specialty.id, license_number=f"TEST-{suffix}")
        patient = Patient(user_id=patient_user.id, tenant_id=admin.tenant_id, allergies=None)
        db.add_all([doctor, patient])
        db.commit()
        return admin.tenant_id, doctor.id, patient.id, suffix
    finally:
        db.close()


def _product(client, token, suffix, sku, name, ingredient):
    response = client.post("/api/v1/pharmacy/catalog", headers=headers(token), json={
        "sku": f"{sku}-{suffix}", "name": name, "active_ingredient": ingredient,
        "generic_name": name, "unit_of_measure": "unit", "product_kind": "medication",
        "sale_condition": "prescription", "jurisdiction_code": "GLOBAL",
        "requires_prescription": True,
    })
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _warehouse_and_batch(client, token, tenant_id, product_id, suffix, qty="10", expiry_days=120):
    warehouse = client.post("/api/v1/pharmacy/operations/warehouses", headers=headers(token),
                            json={"code": f"RX-WH-{suffix}", "name": "Synthetic pharmacy"})
    assert warehouse.status_code == 201, warehouse.text
    warehouse_id = warehouse.json()["id"]
    db = SessionLocal()
    try:
        batch = PharmacyBatch(
            tenant_id=tenant_id, product_id=product_id, warehouse_id=warehouse_id,
            batch_number=f"RX-BATCH-{suffix}", expires_on=date.today() + timedelta(days=expiry_days),
            quantity=Decimal(qty), unit_cost=Decimal("1.0000"),
        )
        db.add(batch)
        db.commit()
    finally:
        db.close()
    return warehouse_id


def test_pharmacy_prescription_review_and_fefo_dispensing(client, admin_token):
    tenant_id, doctor_id, patient_id, suffix = _clinical_fixture()
    product_id = _product(client, admin_token, suffix, "RX", "Synthetic medicine", "test-ingredient")
    warehouse_id = _warehouse_and_batch(client, admin_token, tenant_id, product_id, suffix, qty="2")
    db = SessionLocal()
    try:
        db.add(PharmacyBatch(tenant_id=tenant_id, product_id=product_id, warehouse_id=warehouse_id,
            batch_number=f"RX-BATCH-LATER-{suffix}", expires_on=date.today() + timedelta(days=240),
            quantity=Decimal("8"), unit_cost=Decimal("1.0000")))
        db.commit()
    finally:
        db.close()

    rx = client.post("/api/v1/pharmacy/prescriptions", headers=headers(admin_token), json={
        "prescription_number": f"RX-{suffix}", "patient_id": patient_id, "doctor_id": doctor_id,
        "valid_until": (date.today() + timedelta(days=30)).isoformat(),
        "items": [{"product_id": product_id, "dosage": "1 tablet", "route": "oral",
                   "frequency": "twice daily", "duration_days": 5,
                   "quantity_prescribed": "10", "refills_allowed": 0}],
    })
    assert rx.status_code == 201, rx.text
    prescription_id = rx.json()["id"]
    item_id = rx.json()["items"][0]["id"]

    before_review = client.post("/api/v1/pharmacy/dispenses", headers=headers(admin_token), json={
        "warehouse_id": warehouse_id, "items": [{"prescription_item_id": item_id, "quantity": "1"}],
    })
    assert before_review.status_code == 409

    review = client.post(f"/api/v1/pharmacy/prescriptions/{prescription_id}/review",
                         headers=headers(admin_token), json={})
    assert review.status_code == 200, review.text
    assert review.json()["status"] == "cleared"

    db = SessionLocal()
    try:
        patient = db.get(Patient, patient_id)
        patient.allergies = "newly recorded allergy after review"
        db.commit()
    finally:
        db.close()
    stale_review = client.post("/api/v1/pharmacy/dispenses", headers=headers(admin_token), json={
        "warehouse_id": warehouse_id, "items": [{"prescription_item_id": item_id, "quantity": "1"}],
    })
    assert stale_review.status_code == 409
    assert "review is required again" in stale_review.text.lower()

    db = SessionLocal()
    try:
        patient = db.get(Patient, patient_id)
        patient.allergies = None
        db.commit()
    finally:
        db.close()
    refreshed_review = client.post(f"/api/v1/pharmacy/prescriptions/{prescription_id}/review",
                                   headers=headers(admin_token), json={})
    assert refreshed_review.status_code == 200
    assert refreshed_review.json()["status"] == "cleared"

    dispense = client.post("/api/v1/pharmacy/dispenses", headers=headers(admin_token), json={
        "warehouse_id": warehouse_id, "items": [{"prescription_item_id": item_id, "quantity": "4"}],
    })
    assert dispense.status_code == 201, dispense.text
    assert dispense.json()["prescription_status"] == "partially_dispensed"

    history = client.get("/api/v1/pharmacy/dispenses", headers=headers(admin_token))
    assert history.status_code == 200, history.text
    history_row = next(row for row in history.json() if row["prescription_id"] == prescription_id)
    assert len(history_row["lines"]) == 2
    assert history_row["lines"][0]["batch_number"] == f"RX-BATCH-{suffix}"

    too_much = client.post("/api/v1/pharmacy/dispenses", headers=headers(admin_token), json={
        "warehouse_id": warehouse_id, "items": [{"prescription_item_id": item_id, "quantity": "7"}],
    })
    assert too_much.status_code == 409

    db = SessionLocal()
    try:
        batches = db.query(PharmacyBatch).filter_by(
            product_id=product_id, warehouse_id=warehouse_id
        ).order_by(PharmacyBatch.expires_on).all()
        assert Decimal(batches[0].quantity) == Decimal("0.000")
        assert Decimal(batches[1].quantity) == Decimal("6.000")
    finally:
        db.close()


def test_pharmacy_review_blocks_possible_allergy_match(client, admin_token):
    tenant_id, doctor_id, patient_id, suffix = _clinical_fixture()
    product_id = _product(client, admin_token, suffix, "ALG", "Synthetic antibiotic", "penicillin")
    db = SessionLocal()
    try:
        patient = db.get(Patient, patient_id)
        patient.allergies = "penicillin"
        db.commit()
    finally:
        db.close()

    rx = client.post("/api/v1/pharmacy/prescriptions", headers=headers(admin_token), json={
        "prescription_number": f"ALG-{suffix}", "patient_id": patient_id, "doctor_id": doctor_id,
        "items": [{"product_id": product_id, "dosage": "1 tablet", "frequency": "daily",
                   "quantity_prescribed": "5"}],
    })
    assert rx.status_code == 201, rx.text
    review = client.post(f"/api/v1/pharmacy/prescriptions/{rx.json()['id']}/review",
                         headers=headers(admin_token), json={})
    assert review.status_code == 200, review.text
    assert review.json()["status"] == "blocked"
    assert review.json()["findings"][0]["type"] == "possible_allergy_match"


def test_pharmacy_configured_interaction_requires_pharmacist_acknowledgement(client, admin_token):
    _tenant_id, doctor_id, patient_id, suffix = _clinical_fixture()
    first = _product(client, admin_token, suffix, "INT-A", "Synthetic medicine A", f"ingredient-a-{suffix}")
    second = _product(client, admin_token, suffix, "INT-B", "Synthetic medicine B", f"ingredient-b-{suffix}")
    rule = client.post("/api/v1/pharmacy/interaction-rules", headers=headers(admin_token), json={
        "ingredient_a": f"ingredient-a-{suffix}", "ingredient_b": f"ingredient-b-{suffix}",
        "severity": "moderate", "clinical_note": "Synthetic local review warning for test only.",
        "source_reference": "Synthetic clinic policy TEST-001",
    })
    assert rule.status_code == 201, rule.text

    rx = client.post("/api/v1/pharmacy/prescriptions", headers=headers(admin_token), json={
        "prescription_number": f"INT-{suffix}", "patient_id": patient_id, "doctor_id": doctor_id,
        "items": [
            {"product_id": first, "dosage": "1 unit", "frequency": "daily", "quantity_prescribed": "2"},
            {"product_id": second, "dosage": "1 unit", "frequency": "daily", "quantity_prescribed": "2"},
        ],
    })
    assert rx.status_code == 201, rx.text
    first_review = client.post(f"/api/v1/pharmacy/prescriptions/{rx.json()['id']}/review",
                               headers=headers(admin_token), json={})
    assert first_review.status_code == 200, first_review.text
    assert first_review.json()["status"] == "needs_acknowledgement"

    acknowledged = client.post(f"/api/v1/pharmacy/prescriptions/{rx.json()['id']}/review",
        headers=headers(admin_token), json={
            "acknowledge_warnings": True,
            "override_note": "Reviewed by pharmacist; synthetic test acknowledgement.",
        })
    assert acknowledged.status_code == 200, acknowledged.text
    assert acknowledged.json()["status"] == "reviewed_with_warnings"
