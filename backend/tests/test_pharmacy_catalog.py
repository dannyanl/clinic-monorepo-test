import os
from uuid import uuid4

from app.database.database import SessionLocal
from app.models import PharmacyProduct, Tenant, User
from app.api.v1.endpoints.pharmacy import list_products


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def payload(**overrides):
    data = {
        "sku": f"PH-{uuid4().hex[:10]}",
        "name": "Paracetamol 500 mg",
        "generic_name": "Paracetamol",
        "active_ingredient": "Paracetamol",
        "strength": "500 mg",
        "dosage_form": "tablet",
        "presentation": "Caja x 20",
        "product_kind": "medication",
        "sale_condition": "prescription",
        "jurisdiction_code": "GLOBAL",
        "requires_prescription": True,
    }
    data.update(overrides)
    return data


def test_pharmacy_catalog_create_search_and_archive(client, admin_token):
    # Other suite tests exercise tenant suspension; this test requires an
    # active clinic and restores the prior lifecycle state afterwards.
    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.email == os.environ["FIRST_ADMIN_EMAIL"]).one()
        admin_tenant_id = admin.tenant_id
        tenant = db.get(Tenant, admin_tenant_id)
        previous_status = tenant.status
        tenant.status = "active"
        db.commit()
    finally:
        db.close()

    try:
        created = client.post("/api/v1/pharmacy/catalog", headers=headers(admin_token), json=payload())
        assert created.status_code == 201, created.text
        product = created.json()
        assert product["generic_name"] == "Paracetamol"
        db = SessionLocal()
        try:
            stored = db.get(PharmacyProduct, product["id"])
            owner = db.query(User).filter(User.email == os.environ["FIRST_ADMIN_EMAIL"]).one()
            diagnostics = {
                "stored_tenant_id": stored.tenant_id if stored else None,
                "stored_is_active": stored.is_active if stored else None,
                "admin_tenant_id": owner.tenant_id,
                "tenant_status": db.get(Tenant, owner.tenant_id).status if owner.tenant_id else None,
                "direct_list_count": len(list_products(q=None, db=db, user=owner)),
                "direct_tenant_rows": db.query(PharmacyProduct).filter(PharmacyProduct.tenant_id == owner.tenant_id).count(),
                "direct_active_rows": db.query(PharmacyProduct).filter(PharmacyProduct.tenant_id == owner.tenant_id, PharmacyProduct.is_active.is_(True)).count(),
                "direct_inactive_list_count": len(list_products(q=None, include_inactive=True, db=db, user=owner)),
            }
        finally:
            db.close()
        baseline = client.get("/api/v1/pharmacy/catalog", headers=headers(admin_token))
        assert baseline.status_code == 200
        assert any(row["id"] == product["id"] for row in baseline.json()), f"Unfiltered list returned {baseline.json()}; created product={product}; context={diagnostics}"
        found = client.get("/api/v1/pharmacy/catalog", headers=headers(admin_token), params={"q": "Paracetamol"})
        assert found.status_code == 200
        assert any(row["id"] == product["id"] for row in found.json()), f"Search returned {found.json()}; created product={product}"
        archived = client.delete(f"/api/v1/pharmacy/catalog/{product['id']}", headers=headers(admin_token))
        assert archived.status_code == 204
        active = client.get("/api/v1/pharmacy/catalog", headers=headers(admin_token))
        assert all(row["id"] != product["id"] for row in active.json())
    finally:
        db = SessionLocal()
        try:
            tenant = db.get(Tenant, admin_tenant_id)
            tenant.status = previous_status
            db.commit()
        finally:
            db.close()


def test_pharmacy_catalog_rejects_inconsistent_otc_and_controlled_classification(client, admin_token):
    otc = client.post("/api/v1/pharmacy/catalog", headers=headers(admin_token),
                      json=payload(sale_condition="otc", requires_prescription=True))
    assert otc.status_code == 422
    controlled = client.post("/api/v1/pharmacy/catalog", headers=headers(admin_token),
                             json=payload(controlled_substance=True))
    assert controlled.status_code == 422


def test_pharmacy_catalog_duplicate_sku_is_rejected(client, admin_token):
    data = payload()
    first = client.post("/api/v1/pharmacy/catalog", headers=headers(admin_token), json=data)
    assert first.status_code == 201, first.text
    second = client.post("/api/v1/pharmacy/catalog", headers=headers(admin_token), json=data)
    assert second.status_code == 409
