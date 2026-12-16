


def test_receptionist_can_read_active_clinic_services_for_billing_but_cannot_manage_catalog(
    client, admin_token, receptionist_token,
):
    marker = uuid.uuid4().hex[:8]
    created = client.post("/api/v1/clinic-services", headers=_headers(admin_token), json={
        "name": f"Reception Billing Service {marker}",
        "category": "consultation",
        "duration_minutes": 30,
        "price": "35.00",
        "currency": "USD",
    })
    assert created.status_code == 201, created.text

    visible = client.get(
        "/api/v1/clinic-services",
        headers=_headers(receptionist_token),
    )
    assert visible.status_code == 200, visible.text
    assert any(row["id"] == created.json()["id"] for row in visible.json())

    denied = client.post("/api/v1/clinic-services", headers=_headers(receptionist_token), json={
        "name": f"Reception Must Not Create {marker}",
        "category": "consultation",
        "duration_minutes": 30,
        "price": "10.00",
        "currency": "USD",
    })
    assert denied.status_code == 403
