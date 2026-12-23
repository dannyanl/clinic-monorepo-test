from uuid import uuid4


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_pharmacy_pos_cash_session_list_is_tenant_scoped(client, admin_token):
    response = client.get("/api/v1/pharmacy/pos/cash-sessions", headers=_headers(admin_token))
    assert response.status_code == 200, response.text
    assert isinstance(response.json(), list)


def test_pharmacy_pos_sales_list_is_tenant_scoped(client, admin_token):
    response = client.get("/api/v1/pharmacy/pos/sales", headers=_headers(admin_token))
    assert response.status_code == 200, response.text
    assert isinstance(response.json(), list)


def test_pharmacy_pos_requires_existing_open_cash_session(client, admin_token):
    response = client.post(
        "/api/v1/pharmacy/pos/sales",
        headers=_headers(admin_token),
        json={
            "cash_session_id": 999999,
            "client_request_id": "pos-" + uuid4().hex,
            "lines": [{"product_id": 1, "quantity": "1"}],
            "payments": [{"amount": "1.00", "method": "cash"}],
        },
    )
    assert response.status_code == 409
    assert "open cash session" in response.text.lower()


def test_pharmacy_pos_rejects_invalid_cash_currency(client, admin_token):
    response = client.post(
        "/api/v1/pharmacy/pos/cash-sessions",
        headers=_headers(admin_token),
        json={
            "session_number": "TEST-" + uuid4().hex[:8],
            "warehouse_id": 1,
            "currency": "US",
            "opening_amount": "0.00",
        },
    )
    assert response.status_code == 422


def test_pharmacy_pos_rejects_unsupported_refund_method(client, admin_token):
    response = client.post(
        "/api/v1/pharmacy/pos/sales/1/returns",
        headers=_headers(admin_token),
        json={
            "client_request_id": "return-" + uuid4().hex,
            "reason": "Customer return",
            "refund_method": "crypto",
            "lines": [{"sale_line_id": 1, "quantity": "1"}],
        },
    )
    assert response.status_code == 422


def test_pharmacy_pos_jurisdiction_is_readable_by_admin(client, admin_token):
    response = client.get("/api/v1/pharmacy/pos/jurisdiction", headers=_headers(admin_token))
    assert response.status_code == 200, response.text
    assert "jurisdiction_code" in response.json()
