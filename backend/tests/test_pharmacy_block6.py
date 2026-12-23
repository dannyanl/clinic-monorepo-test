from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.database.database import SessionLocal
from app.models import (
    User, Tenant, PharmacyProduct, PharmacyWarehouse, PharmacyBatch, PHIAccessLog,
)


@pytest.fixture
def pharmacist_token(client, admin_token):
    email = f"pharmacy-user-{uuid4().hex[:10]}@clinic.app"
    created = client.post(
        "/api/v1/staff",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "email": email,
            "full_name": "Pharmacy User",
            "password": "Pharmacy!12345",
            "role": "pharmacist",
        },
    )
    assert created.status_code == 201, created.text
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Pharmacy!12345"},
    )
    assert login.status_code == 200, login.text
    return login.json()["access_token"]


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_pharmacy_insights_dashboard_is_available_to_pharmacist(client, pharmacist_token):
    response = client.get("/api/v1/pharmacy/insights/dashboard", headers=_headers(pharmacist_token))
    assert response.status_code == 200, response.text
    payload = response.json()
    assert "stock" in payload
    assert "sales_by_currency" in payload
    assert "limitations" in payload
    assert "patient_id" not in str(payload)


def test_pharmacy_insights_dashboard_is_denied_to_receptionist(client, receptionist_token):
    response = client.get("/api/v1/pharmacy/insights/dashboard", headers=_headers(receptionist_token))
    assert response.status_code == 403


def test_pharmacy_insights_dashboard_rejects_unbounded_period(client, pharmacist_token):
    response = client.get("/api/v1/pharmacy/insights/dashboard?days=3650", headers=_headers(pharmacist_token))
    assert response.status_code == 422


def test_pharmacy_insights_stock_risk_is_tenant_scoped(client, admin_token):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == __import__("os").environ["FIRST_ADMIN_EMAIL"]).one()
        warehouse = PharmacyWarehouse(
            tenant_id=user.tenant_id, code="INS-" + uuid4().hex[:8], name="Synthetic insights warehouse"
        )
        db.add(warehouse)
        db.flush()
        product = PharmacyProduct(
            tenant_id=user.tenant_id, sku="INS-" + uuid4().hex[:8],
            name="Synthetic expiring product",
        )
        db.add(product)
        db.flush()
        batch = PharmacyBatch(
            tenant_id=user.tenant_id, product_id=product.id, warehouse_id=warehouse.id,
            batch_number="LOT-" + uuid4().hex[:8], expires_on=date.today() + timedelta(days=10),
            quantity=Decimal("5"), unit_cost=Decimal("1"),
        )
        expired_batch = PharmacyBatch(
            tenant_id=user.tenant_id, product_id=product.id, warehouse_id=warehouse.id,
            batch_number="OLD-" + uuid4().hex[:8], expires_on=date.today() - timedelta(days=2),
            quantity=Decimal("2"), unit_cost=Decimal("1"),
        )
        db.add_all([batch, expired_batch])
        db.commit()
        product_name = product.name
    finally:
        db.close()

    response = client.get("/api/v1/pharmacy/insights/dashboard", headers=_headers(admin_token))
    assert response.status_code == 200, response.text
    risks = response.json()["stock"]["at_risk_products"]
    item = next(item for item in risks if item["name"] == product_name)
    assert item["expiring_30d_quantity"] == "5.000"
    assert item["expired_quantity"] == "2.000"
    assert item["on_hand"] == "7.000"
    assert item["next_expiry"] == (date.today() + timedelta(days=10)).isoformat()


def test_pharmacy_insights_audit_is_admin_only_and_redacts_patient_data(client, admin_token, pharmacist_token):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == __import__("os").environ["FIRST_ADMIN_EMAIL"]).one()
        db.add(PHIAccessLog(
            tenant_id=user.tenant_id, user_id=user.id, patient_id=987654,
            action="read", resource="pharmacy_sale", resource_id=12345,
            purpose="PRIVATE CLINICAL NOTE — synthetic audit test",
        ))
        db.commit()
    finally:
        db.close()

    response = client.get("/api/v1/pharmacy/insights/audit", headers=_headers(admin_token))
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total"] >= 1
    assert "patient_id" not in str(payload)
    assert "987654" not in str(payload)
    assert "PRIVATE CLINICAL NOTE" not in str(payload)
    denied = client.get("/api/v1/pharmacy/insights/audit", headers=_headers(pharmacist_token))
    assert denied.status_code == 403



def test_pharmacy_insights_does_not_expose_other_tenant_stock(client, admin_token):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == __import__("os").environ["FIRST_ADMIN_EMAIL"]).one()
        foreign = Tenant(
            slug="pharmacy-insights-" + uuid4().hex[:10],
            name="Foreign synthetic clinic",
            plan="starter",
            status="active",
        )
        db.add(foreign)
        db.flush()
        warehouse = PharmacyWarehouse(
            tenant_id=foreign.id, code="FOREIGN-" + uuid4().hex[:8],
            name="Foreign pharmacy warehouse",
        )
        db.add(warehouse)
        db.flush()
        product = PharmacyProduct(
            tenant_id=foreign.id, sku="FOREIGN-" + uuid4().hex[:8],
            name="FOREIGN TENANT SECRET PRODUCT",
        )
        db.add(product)
        db.flush()
        db.add(PharmacyBatch(
            tenant_id=foreign.id, product_id=product.id, warehouse_id=warehouse.id,
            batch_number="FOREIGN-" + uuid4().hex[:8],
            expires_on=date.today() + timedelta(days=5),
            quantity=Decimal("999"), unit_cost=Decimal("1"),
        ))
        db.commit()
    finally:
        db.close()

    response = client.get("/api/v1/pharmacy/insights/dashboard", headers=_headers(admin_token))
    assert response.status_code == 200, response.text
    payload = response.json()
    assert "FOREIGN TENANT SECRET PRODUCT" not in str(payload)
    assert "999.000" not in payload["stock"]["on_hand_units"]


def test_pharmacy_audit_does_not_expose_other_tenant_events(client, admin_token):
    db = SessionLocal()
    marker = 918273645
    try:
        foreign = Tenant(
            slug="pharmacy-audit-" + uuid4().hex[:10],
            name="Foreign audit clinic",
            plan="starter",
            status="active",
        )
        db.add(foreign)
        db.flush()
        db.add(PHIAccessLog(
            tenant_id=foreign.id, user_id=999, patient_id=888,
            action="read", resource="pharmacy_sale", resource_id=marker,
            purpose="Foreign synthetic audit row",
        ))
        db.commit()
    finally:
        db.close()

    response = client.get("/api/v1/pharmacy/insights/audit", headers=_headers(admin_token))
    assert response.status_code == 200, response.text
    assert marker not in {event["resource_id"] for event in response.json()["events"]}


def test_pharmacy_insights_rejects_foreign_warehouse_filter(client, admin_token):
    db = SessionLocal()
    try:
        foreign = Tenant(
            slug="pharmacy-warehouse-" + uuid4().hex[:10],
            name="Foreign warehouse clinic",
            plan="starter",
            status="active",
        )
        db.add(foreign)
        db.flush()
        warehouse = PharmacyWarehouse(
            tenant_id=foreign.id, code="FOREIGN-" + uuid4().hex[:8],
            name="Foreign warehouse",
        )
        db.add(warehouse)
        db.commit()
        warehouse_id = warehouse.id
    finally:
        db.close()

    response = client.get(
        f"/api/v1/pharmacy/insights/dashboard?warehouse_id={warehouse_id}",
        headers=_headers(admin_token),
    )
    assert response.status_code == 404
