import os
from datetime import date, timedelta
from uuid import uuid4

from app.database.database import SessionLocal
from app.models import User


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_pharmacy_procurement_batches_expiry_and_transfer(client, admin_token):
    suffix = uuid4().hex[:10]
    product_response = client.post("/api/v1/pharmacy/catalog", headers=headers(admin_token), json={
        "sku": f"PH-{suffix}", "name": "Test medicine", "unit_of_measure": "unit",
        "product_kind": "medication", "sale_condition": "prescription",
        "jurisdiction_code": "GLOBAL", "requires_prescription": True,
    })
    assert product_response.status_code == 201, product_response.text
    product_id = product_response.json()["id"]

    source = client.post("/api/v1/pharmacy/operations/warehouses", headers=headers(admin_token),
                         json={"code": f"WH-A-{suffix}", "name": "Main pharmacy"})
    destination = client.post("/api/v1/pharmacy/operations/warehouses", headers=headers(admin_token),
                              json={"code": f"WH-B-{suffix}", "name": "Ward pharmacy"})
    assert source.status_code == 201, source.text
    assert destination.status_code == 201, destination.text
    source_id, destination_id = source.json()["id"], destination.json()["id"]

    supplier = client.post("/api/v1/pharmacy/operations/suppliers", headers=headers(admin_token),
                           json={"code": f"SUP-{suffix}", "name": "Verified supplier"})
    assert supplier.status_code == 201, supplier.text

    order = client.post("/api/v1/pharmacy/operations/purchase-orders", headers=headers(admin_token), json={
        "order_number": f"PO-{suffix}", "supplier_id": supplier.json()["id"],
        "warehouse_id": source_id, "lines": [{"product_id": product_id, "quantity": "10", "unit_cost": "1.2500"}],
    })
    assert order.status_code == 201, order.text

    db = SessionLocal()
    try:
        from app.models.pharmacy_inventory import PharmacyPurchaseOrderLine
        line = db.query(PharmacyPurchaseOrderLine).filter_by(purchase_order_id=order.json()["id"]).one()
        line_id = line.id
    finally:
        db.close()

    expired = client.post(f"/api/v1/pharmacy/operations/purchase-orders/{order.json()['id']}/receive",
        headers=headers(admin_token), json={"lines": [{"line_id": line_id, "quantity": "6",
            "batch_number": f"B-{suffix}", "expires_on": (date.today() - timedelta(days=1)).isoformat()}]})
    assert expired.status_code == 422

    received = client.post(f"/api/v1/pharmacy/operations/purchase-orders/{order.json()['id']}/receive",
        headers=headers(admin_token), json={"lines": [{"line_id": line_id, "quantity": "6",
            "batch_number": f"B-{suffix}", "expires_on": (date.today() + timedelta(days=180)).isoformat()}]})
    assert received.status_code == 200, received.text
    assert received.json()["status"] == "partially_received"

    batches = client.get("/api/v1/pharmacy/operations/batches", headers=headers(admin_token),
                         params={"product_id": product_id, "warehouse_id": source_id})
    assert batches.status_code == 200
    assert len(batches.json()) == 1
    batch_id = batches.json()[0]["id"]

    transfer = client.post("/api/v1/pharmacy/operations/transfers", headers=headers(admin_token), json={
        "transfer_number": f"TR-{suffix}", "source_warehouse_id": source_id,
        "destination_warehouse_id": destination_id,
        "lines": [{"batch_id": batch_id, "quantity": "2"}],
    })
    assert transfer.status_code == 201, transfer.text
    assert transfer.json()["status"] == "completed"

    summary = client.get("/api/v1/pharmacy/operations/stock-summary", headers=headers(admin_token))
    assert summary.status_code == 200
    balances = {(row["product_id"], row["warehouse_id"]): row["quantity"] for row in summary.json()}
    assert balances[(product_id, source_id)] == "4.000"
    assert balances[(product_id, destination_id)] == "2.000"

    alerts = client.get("/api/v1/pharmacy/operations/expiry-alerts", headers=headers(admin_token),
                        params={"days": 365})
    assert alerts.status_code == 200
    assert any(row["batch_id"] == batch_id for row in alerts.json())
