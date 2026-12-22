from tests.test_clinical_consultation_phase28 import _seed_checked_in_visit
from tests.test_clinical_workflow_phase16 import _headers


def _pathology_setup(client, admin_token, receptionist_token):
    appointment_id, patient_id, _doctor_id, doctor_token = _seed_checked_in_visit(
        client, admin_token, receptionist_token,
    )
    admin = _headers(admin_token)
    doctor = _headers(doctor_token)
    encounter = client.post("/api/v1/encounters", headers=doctor, json={
        "patient_id": patient_id, "appointment_id": appointment_id, "encounter_type": "consultation",
    })
    assert encounter.status_code == 201, encounter.text
    payload = {
        "encounter_id": encounter.json()["id"], "accession_number": f"PATH-{patient_id}-001",
        "case_type": "biopsy", "priority": "routine", "clinical_history": "Synthetic history",
        "specimens": [{"barcode": f"PATH-BAR-{patient_id}", "site": "Synthetic skin sample",
                       "container_label": "Container A", "fixative": "Formalin"}],
    }
    created = client.post("/api/v1/pathology", headers=admin, json=payload)
    assert created.status_code == 201, created.text
    return admin, created.json()


def test_pathology_case_stages_and_signed_report(client, admin_token, receptionist_token):
    admin, case = _pathology_setup(client, admin_token, receptionist_token)
    case_id = case["id"]
    for stage in ("grossing", "processing", "slides_ready", "diagnosis_pending"):
        response = client.post(f"/api/v1/pathology/{case_id}/transition", headers=admin,
                               json={"status": stage, "description": "Synthetic workflow event"})
        assert response.status_code == 200, response.text
    draft = client.post(f"/api/v1/pathology/{case_id}/reports", headers=admin, json={
        "macroscopic_description": "Synthetic gross description",
        "microscopic_description": "Synthetic microscopic description",
        "diagnosis": "Synthetic benign finding",
    })
    assert draft.status_code == 201, draft.text
    report = draft.json()["reports"][-1]
    final = client.post(f"/api/v1/pathology/{case_id}/reports/{report['id']}/finalize",
                        headers=admin, json={})
    assert final.status_code == 200, final.text
    assert final.json()["status"] == "reported"
    assert final.json()["reports"][-1]["status"] == "final"
    assert final.json()["reports"][-1]["signed_by_id"] is not None
    from app.models import ClinicalOrder
    from app.database.database import SessionLocal
    db = SessionLocal()
    try:
        order = db.query(ClinicalOrder).filter(ClinicalOrder.id == final.json()["clinical_order_id"]).first()
        assert order.status == "completed"
        assert order.result_summary == "Synthetic benign finding"
    finally:
        db.close()


def test_pathology_amendment_preserves_signed_report(client, admin_token, receptionist_token):
    admin, case = _pathology_setup(client, admin_token, receptionist_token)
    case_id = case["id"]
    for stage in ("grossing", "processing", "slides_ready", "diagnosis_pending"):
        client.post(f"/api/v1/pathology/{case_id}/transition", headers=admin, json={"status": stage})
    first = client.post(f"/api/v1/pathology/{case_id}/reports", headers=admin, json={
        "microscopic_description": "Original synthetic microscopy", "diagnosis": "Original synthetic diagnosis",
    })
    report_id = first.json()["reports"][-1]["id"]
    client.post(f"/api/v1/pathology/{case_id}/reports/{report_id}/finalize", headers=admin, json={})
    amended = client.post(f"/api/v1/pathology/{case_id}/reports/{report_id}/amendments", headers=admin, json={
        "microscopic_description": "Corrected synthetic microscopy", "diagnosis": "Corrected synthetic diagnosis",
        "amendment_reason": "Synthetic transcription correction",
    })
    assert amended.status_code == 201, amended.text
    reports = amended.json()["reports"]
    original = next(x for x in reports if x["id"] == report_id)
    latest = reports[-1]
    assert original["status"] == "final"
    assert original["diagnosis"] == "Original synthetic diagnosis"
    assert latest["status"] == "draft"
    assert latest["amended_from_id"] == report_id


def test_pathology_accession_and_barcode_are_tenant_unique(client, admin_token, receptionist_token):
    admin, case = _pathology_setup(client, admin_token, receptionist_token)
    duplicate_accession = client.post("/api/v1/pathology", headers=admin, json={
        "encounter_id": case["encounter_id"], "accession_number": case["accession_number"],
        "case_type": "cytology", "specimens": [{"barcode": "PATH-OTHER", "site": "Synthetic sample"}],
    })
    assert duplicate_accession.status_code == 409
    duplicate_barcode = client.post("/api/v1/pathology", headers=admin, json={
        "encounter_id": case["encounter_id"], "accession_number": "PATH-UNIQUE-002",
        "case_type": "cytology", "specimens": [{"barcode": case["specimens"][0]["barcode"], "site": "Synthetic sample"}],
    })
    assert duplicate_barcode.status_code == 409



def test_pathology_stages_cannot_be_skipped_or_reversed(client, admin_token, receptionist_token):
    admin, case = _pathology_setup(client, admin_token, receptionist_token)
    case_id = case["id"]
    skipped = client.post(f"/api/v1/pathology/{case_id}/transition", headers=admin,
                          json={"status": "processing"})
    assert skipped.status_code == 409
    advanced = client.post(f"/api/v1/pathology/{case_id}/transition", headers=admin,
                           json={"status": "grossing"})
    assert advanced.status_code == 200
    repeated = client.post(f"/api/v1/pathology/{case_id}/transition", headers=admin,
                           json={"status": "grossing"})
    assert repeated.status_code == 409
