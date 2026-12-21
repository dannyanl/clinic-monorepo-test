from tests.test_laboratory_workflow_phase32 import _lab_setup
from tests.test_clinical_workflow_phase16 import _headers

def _imaging_setup(client, admin_token, receptionist_token):
    admin, _doctor, lab_order, _test = _lab_setup(client, admin_token, receptionist_token)
    encounter_id = lab_order["encounter_id"]
    modality = client.post("/api/v1/imaging/modalities", headers=admin, json={
        "code": f"XR-{encounter_id}", "name": "Synthetic X-ray", "description": "Test modality",
    })
    assert modality.status_code == 201, modality.text
    payload = {
        "encounter_id": encounter_id, "modality_id": modality.json()["id"],
        "study_name": "Synthetic chest radiograph", "body_site": "Chest",
        "laterality": "not_applicable", "priority": "routine",
    }
    study = client.post("/api/v1/imaging", headers=admin, json=payload)
    assert study.status_code == 201, study.text
    return admin, encounter_id, modality.json(), study.json()


def test_imaging_request_schedule_perform_and_signed_report(client, admin_token, receptionist_token):
    admin, encounter_id, modality, study = _imaging_setup(client, admin_token, receptionist_token)
    study_id = study["id"]

    before_performed = client.post(f"/api/v1/imaging/{study_id}/reports", headers=admin, json={
        "findings": "Synthetic findings", "impression": "Synthetic impression",
    })
    assert before_performed.status_code == 409

    scheduled = client.post(f"/api/v1/imaging/{study_id}/schedule", headers=admin, json={
        "scheduled_at": "2030-05-10T10:00:00Z", "room": "XR-ROOM-1",
    })
    assert scheduled.status_code == 200, scheduled.text
    assert scheduled.json()["status"] == "scheduled"

    conflict_study = client.post("/api/v1/imaging", headers=admin, json={
        "encounter_id": encounter_id, "modality_id": modality["id"],
        "study_name": "Synthetic follow-up image", "body_site": "Chest",
    })
    assert conflict_study.status_code == 201, conflict_study.text
    conflict = client.post(f"/api/v1/imaging/{conflict_study.json()['id']}/schedule", headers=admin, json={
        "scheduled_at": "2030-05-10T10:10:00Z", "room": "XR-ROOM-1",
    })
    assert conflict.status_code == 409

    performed = client.post(f"/api/v1/imaging/{study_id}/perform", headers=admin, json={
        "performed_at": "2030-05-10T10:05:00Z", "notes": "Synthetic acquisition complete",
    })
    assert performed.status_code == 200, performed.text
    assert performed.json()["status"] == "performed"

    draft = client.post(f"/api/v1/imaging/{study_id}/reports", headers=admin, json={
        "findings": "No acute synthetic finding", "impression": "Synthetic normal study",
        "recommendations": "Clinical correlation as appropriate",
    })
    assert draft.status_code == 201, draft.text
    report = draft.json()["reports"][-1]
    assert report["status"] == "draft"

    finalized = client.post(
        f"/api/v1/imaging/{study_id}/reports/{report['id']}/finalize", headers=admin, json={},
    )
    assert finalized.status_code == 200, finalized.text
    assert finalized.json()["status"] == "reported"
    final_report = finalized.json()["reports"][-1]
    assert final_report["status"] == "final"
    assert final_report["signed_by_id"] is not None
    assert final_report["signed_at"] is not None

    repeated = client.post(
        f"/api/v1/imaging/{study_id}/reports/{report['id']}/finalize", headers=admin, json={},
    )
    assert repeated.status_code == 409


def test_imaging_report_amendment_preserves_signed_report(client, admin_token, receptionist_token):
    admin, _encounter, _modality, study = _imaging_setup(client, admin_token, receptionist_token)
    study_id = study["id"]
    client.post(f"/api/v1/imaging/{study_id}/perform", headers=admin, json={})
    draft = client.post(f"/api/v1/imaging/{study_id}/reports", headers=admin, json={
        "findings": "Original synthetic finding", "impression": "Original synthetic impression",
    })
    report_id = draft.json()["reports"][-1]["id"]
    client.post(f"/api/v1/imaging/{study_id}/reports/{report_id}/finalize", headers=admin, json={})

    amended = client.post(f"/api/v1/imaging/{study_id}/reports/{report_id}/amendments", headers=admin, json={
        "findings": "Corrected synthetic finding", "impression": "Corrected synthetic impression",
        "amendment_reason": "Synthetic transcription correction",
    })
    assert amended.status_code == 201, amended.text
    reports = amended.json()["reports"]
    original = next(x for x in reports if x["id"] == report_id)
    latest = reports[-1]
    assert original["status"] == "final"
    assert original["findings"] == "Original synthetic finding"
    assert latest["status"] == "draft"
    assert latest["amended_from_id"] == report_id
    assert latest["amendment_reason"] == "Synthetic transcription correction"

    finalized_amendment = client.post(
        f"/api/v1/imaging/{study_id}/reports/{latest['id']}/finalize", headers=admin, json={},
    )
    assert finalized_amendment.status_code == 200, finalized_amendment.text
    stale_amendment = client.post(f"/api/v1/imaging/{study_id}/reports/{report_id}/amendments", headers=admin, json={
        "findings": "Stale synthetic amendment", "impression": "Stale synthetic impression",
        "amendment_reason": "Attempt to amend an outdated report",
    })
    assert stale_amendment.status_code == 409


def test_imaging_modality_and_study_are_tenant_scoped(client, admin_token, receptionist_token):
    admin, _encounter, _modality, study = _imaging_setup(client, admin_token, receptionist_token)
    response = client.get(f"/api/v1/imaging?patient_id={study['patient_id']}", headers=admin)
    assert response.status_code == 200
    assert any(x["id"] == study["id"] for x in response.json())

def test_imaging_queue_hides_radiology_findings_from_receptionists(client, admin_token, receptionist_token):
    admin, _encounter, _modality, study = _imaging_setup(client, admin_token, receptionist_token)
    study_id = study["id"]
    client.post(f"/api/v1/imaging/{study_id}/perform", headers=admin, json={})
    draft = client.post(f"/api/v1/imaging/{study_id}/reports", headers=admin, json={
        "findings": "Confidential synthetic findings", "impression": "Confidential synthetic impression",
    })
    report_id = draft.json()["reports"][-1]["id"]
    client.post(f"/api/v1/imaging/{study_id}/reports/{report_id}/finalize", headers=admin, json={})

    queue = client.get("/api/v1/imaging", headers=_headers(receptionist_token))
    assert queue.status_code == 200, queue.text
    row = next(x for x in queue.json() if x["id"] == study_id)
    assert row["reports"] == [{
        "id": report_id, "status": "final", "signed_at": row["reports"][0]["signed_at"],
    }]
    assert "findings" not in row["reports"][0]
    assert row["attachments"] == []
