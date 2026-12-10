"""Inventory stock and audit-history security tests."""
from uuid import uuid4


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _create_item(client, token: str, *, stock: int = 10, medication_type: str = "supply") -> int:
    response = client.post("/api/v1/inventory", headers=_headers(token), json={
        "sku": f"INV-{uuid4().hex[:12]}",
        "name": "Test inventory item",
        "unit": "unit",
        "stock": stock,
        "min_stock": 1,
        "cost": 5.25,
        "medication_type": medication_type,
    })
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_inventory_archive_preserves_movement_history(client, admin_token):
    item_id = _create_item(client, admin_token)
    movement = client.post(
        f"/api/v1/inventory/{item_id}/movement",
        headers=_headers(admin_token),
        json={"delta": -2, "movement_type": "manual", "reason": "Test consumption"},
    )
    assert movement.status_code == 200, movement.text
    assert movement.json()["stock"] == 8

    archived = client.delete(
        f"/api/v1/inventory/{item_id}",
        headers=_headers(admin_token),
    )
    assert archived.status_code == 204

    items = client.get("/api/v1/inventory", headers=_headers(admin_token))
    assert all(item["id"] != item_id for item in items.json())

    history = client.get(
        f"/api/v1/inventory/{item_id}/movements",
        headers=_headers(admin_token),
    )
    assert history.status_code == 200
    assert len(history.json()) == 2
    assert {entry["delta"] for entry in history.json()} == {-2, 10}

    blocked = client.post(
        f"/api/v1/inventory/{item_id}/movement",
        headers=_headers(admin_token),
        json={"delta": 1, "movement_type": "purchase"},
    )
    assert blocked.status_code == 404


def test_inventory_rejects_zero_movement_and_invalid_stock(client, admin_token):
    zero = client.post("/api/v1/inventory", headers=_headers(admin_token), json={
        "sku": f"INV-{uuid4().hex[:12]}",
        "name": "Invalid stock",
        "stock": -1,
    })
    assert zero.status_code == 422

    item_id = _create_item(client, admin_token)
    response = client.post(
        f"/api/v1/inventory/{item_id}/movement",
        headers=_headers(admin_token),
        json={"delta": 0, "movement_type": "manual"},
    )
    assert response.status_code == 400


def test_prescription_dispensing_requires_a_valid_clinic_prescription(client, admin_token):
    item_id = _create_item(client, admin_token, medication_type="prescription")
    missing = client.post(
        f"/api/v1/inventory/{item_id}/movement",
        headers=_headers(admin_token),
        json={"delta": -1, "movement_type": "prescription_dispensed"},
    )
    assert missing.status_code == 400
    assert "prescription is required" in missing.json()["detail"]

    positive = client.post(
        f"/api/v1/inventory/{item_id}/movement",
        headers=_headers(admin_token),
        json={
            "delta": 1,
            "movement_type": "prescription_dispensed",
            "prescription_id": 999999,
        },
    )
    assert positive.status_code == 400
