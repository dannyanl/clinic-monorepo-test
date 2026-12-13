from uuid import uuid4

from app.core.security import hash_password
from app.database.database import SessionLocal
from app.models import SaaSInvoice, SaaSPlan, SaaSSubscription, SaaSUsageCounter, Tenant, User


def _make_user(role="superadmin", tenant_id=None):
    return User(
        email=f"saas-{role}-{uuid4().hex}@example.test",
        full_name="SaaS Dashboard Test",
        hashed_password=hash_password("SaasDashboardPassword123!"),
        role=role, tenant_id=tenant_id, is_active=True, email_verified=True,
    )


def test_saas_admin_dashboard_is_superadmin_only(client):
    db = SessionLocal()
    try:
        tenant = Tenant(slug=f"saas-{uuid4().hex[:10]}", name="SaaS Clinic", plan="starter", status="active")
        db.add(tenant)
        db.flush()
        admin = _make_user("admin", tenant.id)
        db.add(admin)
        db.commit()
        admin_email = admin.email
    finally:
        db.close()

    login = client.post("/api/v1/auth/login", json={
        "email": admin_email, "password": "SaasDashboardPassword123!",
    })
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    for path in ("/overview", "/subscriptions", "/invoices", "/usage"):
        response = client.get(f"/api/v1/superadmin/saas{path}", headers=headers)
        assert response.status_code == 403, (path, response.text)


def test_saas_admin_overview_and_lists_exclude_provider_secrets(client):
    db = SessionLocal()
    try:
        suffix = uuid4().hex[:10]
        tenant = Tenant(slug=f"dash-{suffix}", name="Dashboard Clinic", plan="starter", status="active")
        plan = SaaSPlan(
            code=f"dash-{suffix}", name="Dashboard Plan", currency="USD",
            monthly_price_cents=12000, yearly_price_cents=120000,
            max_staff=10, max_doctors=5, max_patients=100, max_appointments_month=1000,
            features=[], is_active=True,
        )
        db.add_all([tenant, plan])
        db.flush()
        subscription = SaaSSubscription(
            tenant_id=tenant.id, plan_id=plan.id, provider="stripe", status="active",
            billing_interval="month", provider_customer_id="cus_private",
            provider_subscription_id="sub_private",
        )
        db.add(subscription)
        invoice = SaaSInvoice(
            tenant_id=tenant.id, subscription_id=None, provider_invoice_id=f"in-{suffix}",
            invoice_number="INV-DASH", status="paid", amount_due_cents=12000,
            amount_paid_cents=12000, currency="USD",
        )
        db.add(invoice)
        db.add(SaaSUsageCounter(
            tenant_id=tenant.id, metric="patients", period_start=__import__("datetime").datetime(2026, 12, 1, tzinfo=__import__("datetime").timezone.utc),
            period_end=__import__("datetime").datetime(2027, 1, 1, tzinfo=__import__("datetime").timezone.utc), quantity=42,
        ))
        superadmin = _make_user()
        db.add(superadmin)
        db.commit()
        email = superadmin.email
    finally:
        db.close()

    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": "SaasDashboardPassword123!",
    })
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    overview = client.get("/api/v1/superadmin/saas/overview", headers=headers)
    assert overview.status_code == 200, overview.text
    assert overview.json()["mrr_by_currency"]["USD"] >= 120
    subscriptions = client.get("/api/v1/superadmin/saas/subscriptions", headers=headers)
    assert subscriptions.status_code == 200
    payload = subscriptions.json()
    assert any(item["tenant_name"] == "Dashboard Clinic" for item in payload["items"])
    assert "provider_customer_id" not in str(payload)
    assert "sub_private" not in str(payload)
    invoices = client.get("/api/v1/superadmin/saas/invoices", headers=headers)
    assert invoices.status_code == 200
    assert any(item["invoice_number"] == "INV-DASH" for item in invoices.json()["items"])
    usage = client.get("/api/v1/superadmin/saas/usage", headers=headers)
    assert usage.status_code == 200
    assert any(item["quantity"] == 42 for item in usage.json()["items"])
