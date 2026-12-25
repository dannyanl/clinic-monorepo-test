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


def test_partial_refund_rounding_never_overpays_line_total():
    from decimal import Decimal
    from app.api.v1.endpoints.pharmacy_pos import _return_line_refund_amount

    line_total = Decimal("0.05")
    quantity = Decimal("3")
    returned = Decimal("0")
    refunds = []
    for _ in range(3):
        amount = _return_line_refund_amount(line_total, quantity, returned, Decimal("1"))
        refunds.append(amount)
        returned += Decimal("1")
    assert refunds == [Decimal("0.02"), Decimal("0.01"), Decimal("0.02")]
    assert sum(refunds, Decimal("0")) == line_total


def test_cash_refund_is_reconciled_to_receiving_session_not_original_sale_session(client, admin_token):
    import os
    import os
    from decimal import Decimal
    from app.database.database import SessionLocal
    from app.models import (
        User, PharmacyWarehouse, PharmacyCashSession, PharmacySale,
        PharmacySalePayment, PharmacySaleReturn,
    )

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == os.environ["FIRST_ADMIN_EMAIL"]).one()
        warehouse = PharmacyWarehouse(
            tenant_id=user.tenant_id,
            code="POS-" + uuid4().hex[:8],
            name="POS reconciliation test",
        )
        db.add(warehouse)
        db.flush()

        original = PharmacyCashSession(
            tenant_id=user.tenant_id, warehouse_id=warehouse.id,
            session_number="ORIG-" + uuid4().hex[:8], status="closed",
            currency="USD", opening_amount=Decimal("10.00"),
            closing_amount=Decimal("20.00"), opened_by_id=user.id,
            closed_by_id=user.id,
        )
        db.add(original)
        db.flush()
        receiving = PharmacyCashSession(
            tenant_id=user.tenant_id, warehouse_id=warehouse.id,
            session_number="REFUND-" + uuid4().hex[:8], status="open",
            currency="USD", opening_amount=Decimal("5.00"),
            closing_amount=Decimal("0.00"), opened_by_id=user.id,
        )
        db.add(receiving)
        db.flush()

        sale = PharmacySale(
            tenant_id=user.tenant_id, warehouse_id=warehouse.id,
            cash_session_id=original.id, sale_number="SALE-" + uuid4().hex[:8],
            currency="USD", status="partially_refunded",
            subtotal=Decimal("10.00"), tax_total=Decimal("0.00"),
            discount_total=Decimal("0.00"), total=Decimal("10.00"),
            amount_paid=Decimal("10.00"), cashier_id=user.id,
        )
        db.add(sale)
        db.flush()
        db.add(PharmacySalePayment(
            tenant_id=user.tenant_id, sale_id=sale.id,
            cash_session_id=original.id, amount=Decimal("10.00"),
            currency="USD", method="cash", received_by_id=user.id,
        ))
        db.add(PharmacySaleReturn(
            tenant_id=user.tenant_id, sale_id=sale.id,
            cash_session_id=receiving.id,
            return_number="RET-" + uuid4().hex[:8],
            client_request_id="return-" + uuid4().hex,
            refund_total=Decimal("4.00"), reason="Test refund",
            refund_method="cash", processed_by_id=user.id,
        ))
        db.commit()
        original_id, receiving_id = original.id, receiving.id
    finally:
        db.close()

    response = client.get(
        "/api/v1/pharmacy/pos/cash-sessions",
        headers=_headers(admin_token),
    )
    assert response.status_code == 200, response.text
    sessions = {item["id"]: item for item in response.json()}
    assert sessions[original_id]["expected_cash"] == "20.00"
    assert sessions[original_id]["cash_refunded"] == "0.00"
    assert sessions[receiving_id]["expected_cash"] == "1.00"
    assert sessions[receiving_id]["cash_refunded"] == "4.00"


def test_pharmacy_pos_is_denied_to_receptionist_without_pos_permission(client, receptionist_token):
    response = client.get(
        "/api/v1/pharmacy/pos/cash-sessions",
        headers=_headers(receptionist_token),
    )
    assert response.status_code == 403


def test_pharmacy_pos_cash_sessions_do_not_leak_other_tenants(client, admin_token):
    import os
    from decimal import Decimal
    from app.database.database import SessionLocal
    from app.models import User, Tenant, PharmacyWarehouse, PharmacyCashSession

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == os.environ["FIRST_ADMIN_EMAIL"]).one()
        other_tenant = Tenant(
            slug="pos-isolation-" + uuid4().hex[:10],
            name="POS isolation test clinic",
            plan="starter",
            status="active",
        )
        db.add(other_tenant)
        db.flush()
        warehouse = PharmacyWarehouse(
            tenant_id=other_tenant.id,
            code="OTHER-" + uuid4().hex[:8],
            name="Foreign warehouse",
        )
        db.add(warehouse)
        db.flush()
        foreign_session = PharmacyCashSession(
            tenant_id=other_tenant.id,
            warehouse_id=warehouse.id,
            session_number="FOREIGN-" + uuid4().hex[:8],
            status="open",
            currency="USD",
            opening_amount=Decimal("0.00"),
            closing_amount=Decimal("0.00"),
            opened_by_id=user.id,
        )
        db.add(foreign_session)
        db.commit()
        foreign_session_id = foreign_session.id
    finally:
        db.close()

    response = client.get(
        "/api/v1/pharmacy/pos/cash-sessions",
        headers=_headers(admin_token),
    )
    assert response.status_code == 200, response.text
    assert foreign_session_id not in {item["id"] for item in response.json()}


def test_cash_returns_use_current_open_session_and_cumulative_rounding(client, admin_token):
    import os
    from decimal import Decimal
    from app.database.database import SessionLocal
    from app.models import (
        User, PharmacyProduct, PharmacyWarehouse, PharmacyBatch,
        PharmacyCashSession, PharmacySale, PharmacySaleLine,
    )

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == os.environ["FIRST_ADMIN_EMAIL"]).one()
        warehouse = PharmacyWarehouse(
            tenant_id=user.tenant_id, code="RET-" + uuid4().hex[:8],
            name="Cash return integration warehouse",
        )
        db.add(warehouse)
        db.flush()
        original = PharmacyCashSession(
            tenant_id=user.tenant_id, warehouse_id=warehouse.id,
            session_number="CLOSED-" + uuid4().hex[:8], status="closed",
            currency="USD", opening_amount=Decimal("0.00"),
            closing_amount=Decimal("0.05"), opened_by_id=user.id,
            closed_by_id=user.id,
        )
        db.add(original)
        db.flush()
        receiving = PharmacyCashSession(
            tenant_id=user.tenant_id, warehouse_id=warehouse.id,
            session_number="OPEN-" + uuid4().hex[:8], status="open",
            currency="USD", opening_amount=Decimal("1.00"),
            closing_amount=Decimal("0.00"), opened_by_id=user.id,
        )
        db.add(receiving)
        db.flush()
        product = PharmacyProduct(
            tenant_id=user.tenant_id, sku="RET-" + uuid4().hex[:8],
            name="Synthetic OTC return test product",
            sale_condition="otc", requires_prescription=False,
            controlled_substance=False, jurisdiction_code="GLOBAL",
        )
        db.add(product)
        db.flush()
        batch = PharmacyBatch(
            tenant_id=user.tenant_id, product_id=product.id,
            warehouse_id=warehouse.id, batch_number="B-" + uuid4().hex[:8],
            expires_on=__import__("datetime").date.today(),
            quantity=Decimal("0.000"), unit_cost=Decimal("0.0000"),
        )
        db.add(batch)
        db.flush()
        sale = PharmacySale(
            tenant_id=user.tenant_id, warehouse_id=warehouse.id,
            cash_session_id=original.id, sale_number="SALE-" + uuid4().hex[:8],
            currency="USD", status="paid", subtotal=Decimal("0.05"),
            tax_total=Decimal("0.00"), discount_total=Decimal("0.00"),
            total=Decimal("0.05"), amount_paid=Decimal("0.05"),
            cashier_id=user.id,
        )
        db.add(sale)
        db.flush()
        line = PharmacySaleLine(
            tenant_id=user.tenant_id, sale_id=sale.id, product_id=product.id,
            batch_id=batch.id, product_name=product.name, sku=product.sku,
            quantity=Decimal("3.000"), returned_quantity=Decimal("0.000"),
            unit_price=Decimal("0.0167"), unit_cost=Decimal("0.0000"),
            tax_rate=Decimal("0.00"), line_subtotal=Decimal("0.05"),
            line_cost=Decimal("0.00"), line_tax=Decimal("0.00"),
            line_total=Decimal("0.05"),
        )
        db.add(line)
        db.commit()
        sale_id, line_id, receiving_id = sale.id, line.id, receiving.id
    finally:
        db.close()

    refunds = []
    for index in range(3):
        response = client.post(
            f"/api/v1/pharmacy/pos/sales/{sale_id}/returns",
            headers=_headers(admin_token),
            json={
                "client_request_id": f"partial-return-{uuid4().hex}",
                "reason": "Synthetic partial return",
                "refund_method": "cash",
                "lines": [{"sale_line_id": line_id, "quantity": "1"}],
            },
        )
        assert response.status_code == 201, response.text
        assert response.json()["cash_session_id"] == receiving_id
        refunds.append(Decimal(response.json()["refund_total"]))

    assert refunds == [Decimal("0.02"), Decimal("0.01"), Decimal("0.02")]


def test_return_idempotency_rejects_payload_changes():
    from decimal import Decimal
    from types import SimpleNamespace
    from app.api.v1.endpoints.pharmacy_pos import ReturnIn, _return_matches_request

    class Query:
        def __init__(self, rows):
            self.rows = rows

        def filter_by(self, **kwargs):
            return self

        def all(self):
            return self.rows

    class FakeDB:
        def query(self, model):
            return Query([SimpleNamespace(sale_line_id=7, quantity=Decimal("1.000"))])

    stored = SimpleNamespace(
        id=11, tenant_id=3, reason="Customer changed mind", refund_method="cash"
    )
    same = ReturnIn(
        client_request_id="return-key-0001",
        reason="Customer changed mind",
        refund_method="cash",
        lines=[{"sale_line_id": 7, "quantity": "1"}],
    )
    changed_reason = ReturnIn(
        client_request_id="return-key-0001",
        reason="Damaged product",
        refund_method="cash",
        lines=[{"sale_line_id": 7, "quantity": "1"}],
    )
    changed_quantity = ReturnIn(
        client_request_id="return-key-0001",
        reason="Customer changed mind",
        refund_method="cash",
        lines=[{"sale_line_id": 7, "quantity": "2"}],
    )
    assert _return_matches_request(stored, same, FakeDB())
    assert not _return_matches_request(stored, changed_reason, FakeDB())
    assert not _return_matches_request(stored, changed_quantity, FakeDB())
