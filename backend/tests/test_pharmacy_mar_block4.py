from datetime import datetime, timezone
from uuid import uuid4


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _base_payload(**overrides):
    payload = {
        "prescription_item_id": 1,
        "dispense_line_id": 1,
        "quantity": "1.000",
        "scheduled_for": datetime.now(timezone.utc).isoformat(),
        "status": "administered",
        "dose": "1 tablet",
        "route": "oral",
        "inpatient_admission_id": 1,
        "client_request_id": f"mar-{uuid4().hex}",
    }
    payload.update(overrides)
    return payload


def test_mar_list_requires_authenticated_clinical_context(client, admin_token):
    response = client.get("/api/v1/pharmacy/administrations", headers=_headers(admin_token))
    assert response.status_code == 200, response.text
    assert isinstance(response.json(), list)


def test_mar_rejects_unknown_status_before_database_mutation(client, admin_token):
    response = client.post(
        "/api/v1/pharmacy/administrations",
        headers=_headers(admin_token),
        json=_base_payload(status="unknown"),
    )
    assert response.status_code == 422
    assert "Unsupported medication administration status" in response.text


def test_mar_requires_actual_timestamp_for_administered_dose(client, admin_token):
    response = client.post(
        "/api/v1/pharmacy/administrations",
        headers=_headers(admin_token),
        json=_base_payload(),
    )
    assert response.status_code == 422
    assert "administered_at is required" in response.text


def test_mar_requires_reason_when_dose_not_administered(client, admin_token):
    response = client.post(
        "/api/v1/pharmacy/administrations",
        headers=_headers(admin_token),
        json=_base_payload(status="held", administered_at=None, reason=""),
    )
    assert response.status_code == 422
    assert "A reason is required" in response.text


def test_mar_requires_timezone_aware_timestamps(client, admin_token):
    response = client.post(
        "/api/v1/pharmacy/administrations",
        headers=_headers(admin_token),
        json=_base_payload(scheduled_for="2026-12-23T10:00:00"),
    )
    assert response.status_code == 422
    assert "must include a timezone" in response.text
