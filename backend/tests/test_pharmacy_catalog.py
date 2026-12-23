from uuid import uuid4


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
    created = client.post("/api/v1/pharmacy/catalog", headers=headers(admin_token), json=payload())
    assert created.status_code == 201, created.text
    product = created.json()
    assert product["generic_name"] == "Paracetamol"
    baseline = client.get("/api/v1/pharmacy/catalog", headers=headers(admin_token))
    assert baseline.status_code == 200
    assert any(row["id"] == product["id"] for row in baseline.json()), f"Unfiltered list returned {baseline.json()}; created product={product}"
    found = client.get("/api/v1/pharmacy/catalog", headers=headers(admin_token), params={"q": "Paracetamol"})
    assert found.status_code == 200
    assert any(row["id"] == product["id"] for row in found.json()), f"Search returned {found.json()}; created product={product}"
    archived = client.delete(f"/api/v1/pharmacy/catalog/{product['id']}", headers=headers(admin_token))
    assert archived.status_code == 204
    active = client.get("/api/v1/pharmacy/catalog", headers=headers(admin_token))
    assert all(row["id"] != product["id"] for row in active.json())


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
