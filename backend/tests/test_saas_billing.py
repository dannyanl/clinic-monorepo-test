from uuid import uuid4

from app.models import (
    Doctor, Patient, SaaSPlan, SaaSSubscription, Tenant, User,
)
from app.services.saas_billing_service import assert_plan_feature, assert_plan_limit, get_usage_snapshot, record_usage
from app.database.database import SessionLocal
from app.core.security import hash_password


def _tenant(db):
    suffix = uuid4().hex[:10]
    tenant = Tenant(slug=f"billing-{suffix}", name="Billing Clinic", plan="starter", status="active")
    db.add(tenant)
    db.flush()
    return tenant


def _seed_plans(db):
    defaults = [
        ("starter", "Starter", 0, 0, 5, 2, 250, 500),
        ("professional", "Professional", None, None, 20, 10, 2500, 5000),
        ("business", "Business", None, None, 100, 50, 25000, 50000),
        ("enterprise", "Enterprise", None, None, None, None, None, None),
    ]
    for code, name, monthly, yearly, staff, doctors, patients, appointments in defaults:
        if not db.query(SaaSPlan).filter(SaaSPlan.code == code).first():
            db.add(SaaSPlan(
                code=code, name=name, currency="USD",
                monthly_price_cents=monthly, yearly_price_cents=yearly,
                max_staff=staff, max_doctors=doctors, max_patients=patients,
                max_appointments_month=appointments, features=[], is_active=True,
            ))
    db.commit()


def test_public_plan_catalog_is_available(client):
    db = SessionLocal()
    try:
        _seed_plans(db)
    finally:
        db.close()
    response = client.get("/api/v1/billing/plans")
    assert response.status_code == 200, response.text
    codes = {item["code"] for item in response.json()}
    assert {"starter", "professional", "business", "enterprise"} <= codes


def test_billing_endpoints_require_clinic_admin(client):
    email = f"billing-patient-{uuid4().hex}@clinic.app"
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        user = User(
            email=email, full_name="Billing Patient",
            hashed_password=hash_password("BillingPatientPassword123!"), role="patient",
            tenant_id=tenant.id, is_active=True, email_verified=True,
        )
        db.add(user)
        db.commit()
    finally:
        db.close()

    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": "BillingPatientPassword123!",
    })
    assert login.status_code == 200, login.text
    response = client.get(
        "/api/v1/billing/subscription",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert response.status_code == 403


def test_plan_limit_raises_payment_required_for_exhausted_doctor_quota():
    db = SessionLocal()
    try:
        plan_code = f"limited-{uuid4().hex[:8]}"
        plan = SaaSPlan(
            code=plan_code, name="Limited", currency="USD", monthly_price_cents=0,
            yearly_price_cents=0, max_staff=5, max_doctors=1, max_patients=100,
            max_appointments_month=100, features=[], is_active=True,
        )
        db.add(plan)
        tenant = _tenant(db)
        tenant.plan = plan_code
        from app.models import Specialty
        specialty = Specialty(name=f"Billing Specialty {uuid4().hex[:8]}")
        db.add(specialty)
        db.flush()
        first_user = User(
            email=f"bill-doc-{uuid4().hex}@clinic.app", full_name="First Doctor",
            hashed_password="x", role="doctor", tenant_id=tenant.id,
        )
        db.add(first_user)
        db.flush()
        db.add(Doctor(user_id=first_user.id, specialty_id=specialty.id, tenant_id=tenant.id, license_number=f"LIC-{uuid4().hex[:10]}"))
        db.commit()
        from fastapi import HTTPException
        try:
            assert_plan_limit(db, tenant.id, "doctors")
            assert False, "Expected plan limit to reject a second doctor"
        except HTTPException as exc:
            assert exc.status_code == 402
            assert exc.detail["code"] == "plan_limit_reached"
    finally:
        db.rollback()
        db.close()


def test_clinic_admin_can_select_free_plan(client):
    seed_db = SessionLocal()
    try:
        _seed_plans(seed_db)
    finally:
        seed_db.close()
    email = f"billing-admin-{uuid4().hex}@clinic.app"
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        user = User(
            email=email, full_name="Clinic Billing Admin",
            hashed_password=hash_password("BillingAdminPassword123!"),
            role="admin", tenant_id=tenant.id, is_active=True, email_verified=True,
        )
        db.add(user)
        db.commit()
    finally:
        db.close()

    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": "BillingAdminPassword123!",
    })
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    checkout = client.post(
        "/api/v1/billing/checkout",
        headers=headers,
        json={"plan_code": "starter", "interval": "month"},
    )
    assert checkout.status_code == 200, checkout.text
    assert checkout.json()["status"] == "active"
    current = client.get("/api/v1/billing/subscription", headers=headers)
    assert current.status_code == 200, current.text
    assert current.json()["plan"]["code"] == "starter"


def test_usage_counter_increments_within_the_tenant_period():
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        record_usage(db, tenant.id, "appointments_month", 3)
        db.commit()
        from app.models import SaaSUsageCounter
        counter = db.query(SaaSUsageCounter).filter(
            SaaSUsageCounter.tenant_id == tenant.id,
            SaaSUsageCounter.metric == "appointments_month",
        ).one()
        assert counter.quantity == 3
    finally:
        db.rollback()
        db.close()


def test_usage_snapshot_is_tenant_scoped():
    db = SessionLocal()
    try:
        tenant_a = _tenant(db)
        tenant_b = _tenant(db)
        result_a = get_usage_snapshot(db, tenant_a.id)
        result_b = get_usage_snapshot(db, tenant_b.id)
        assert result_a["doctors"] == 0
        assert result_b["doctors"] == 0
        assert result_a["period_start"].tzinfo is not None
    finally:
        db.rollback()
        db.close()



def test_plan_feature_gate_rejects_features_not_included_in_plan():
    db = SessionLocal()
    try:
        plan_code = f"no-tele-{uuid4().hex[:8]}"
        db.add(SaaSPlan(
            code=plan_code, name="No Telemedicine", currency="USD",
            monthly_price_cents=0, yearly_price_cents=0, features=[], is_active=True,
        ))
        tenant = _tenant(db)
        tenant.plan = plan_code
        db.commit()
        from fastapi import HTTPException
        try:
            assert_plan_feature(db, tenant.id, "telemedicine")
            assert False, "Expected feature gate to reject telemedicine"
        except HTTPException as exc:
            assert exc.status_code == 402
            assert exc.detail["code"] == "plan_feature_unavailable"
    finally:
        db.rollback()
        db.close()



def test_plan_limit_raises_payment_required_for_exhausted_patient_quota():
    db = SessionLocal()
    try:
        plan_code = f"patient-limited-{uuid4().hex[:8]}"
        db.add(SaaSPlan(
            code=plan_code, name="Patient Limited", currency="USD",
            monthly_price_cents=0, yearly_price_cents=0,
            max_staff=5, max_doctors=2, max_patients=1,
            max_appointments_month=100, features=[], is_active=True,
        ))
        tenant = _tenant(db)
        tenant.plan = plan_code
        user = User(
            email=f"bill-patient-{uuid4().hex}@clinic.app",
            full_name="Existing Patient", hashed_password="x",
            role="patient", tenant_id=tenant.id,
        )
        db.add(user)
        db.flush()
        db.add(Patient(user_id=user.id, tenant_id=tenant.id))
        db.commit()
        from fastapi import HTTPException
        try:
            assert_plan_limit(db, tenant.id, "patients")
            assert False, "Expected plan limit to reject an additional patient"
        except HTTPException as exc:
            assert exc.status_code == 402
            assert exc.detail["code"] == "plan_limit_reached"
    finally:
        db.rollback()
        db.close()



def test_subscription_keeps_contracted_price_when_plan_catalog_changes():
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        plan = SaaSPlan(
            code=f"snapshot-{uuid4().hex[:8]}", name="Snapshot Plan",
            currency="USD", monthly_price_cents=4900, yearly_price_cents=49000,
            max_staff=10, max_doctors=5, max_patients=1000,
            max_appointments_month=2000, features=["reports"], is_active=True,
        )
        db.add(plan)
        db.flush()
        subscription = SaaSSubscription(
            tenant_id=tenant.id, plan_id=plan.id, provider="stripe",
            status="active", billing_interval="month",
            plan_code_snapshot=plan.code, plan_name_snapshot=plan.name,
            currency=plan.currency, unit_amount_cents=4900,
        )
        db.add(subscription)
        db.commit()

        plan.monthly_price_cents = 6900
        plan.name = "Renamed Plan"
        db.commit()
        db.refresh(subscription)

        assert subscription.unit_amount_cents == 4900
        assert subscription.currency == "USD"
        assert subscription.plan_code_snapshot == plan.code
        assert subscription.plan_name_snapshot == "Snapshot Plan"
        assert subscription.plan.monthly_price_cents == 6900
    finally:
        db.rollback()
        db.close()


def test_stripe_webhook_ordering_rejects_older_events_and_accepts_newer_events():
    from app.api.v1.endpoints.billing import _is_newer_stripe_event

    assert _is_newer_stripe_event(200, 100) is True
    assert _is_newer_stripe_event(99, 100) is False
    assert _is_newer_stripe_event(100, None) is True
    assert _is_newer_stripe_event(101, 100) is True
    assert _is_newer_stripe_event(100, 100) is False


def test_checkout_provider_failure_keeps_subscription_retryable(client, monkeypatch):
    import stripe
    from app.config.settings import settings

    email = f"billing-checkout-failure-{uuid4().hex}@clinic.app"
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        plan = SaaSPlan(
            code=f"paid-{uuid4().hex[:8]}", name="Paid Plan", currency="USD",
            monthly_price_cents=1900, yearly_price_cents=19000,
            max_staff=10, max_doctors=5, max_patients=1000,
            max_appointments_month=2000, features=[], is_active=True,
        )
        user = User(
            email=email, full_name="Checkout Failure Admin",
            hashed_password=hash_password("CheckoutFailurePassword123!"),
            role="admin", tenant_id=tenant.id, is_active=True, email_verified=True,
        )
        db.add_all([plan, user])
        db.commit()
        plan_code = plan.code
    finally:
        db.close()

    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": "CheckoutFailurePassword123!",
    })
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    attempts = []

    def fail_checkout(**kwargs):
        attempts.append(kwargs)
        raise RuntimeError("simulated Stripe network failure")

    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_checkout_failure")
    monkeypatch.setattr(stripe.checkout.Session, "create", fail_checkout)

    response = client.post(
        "/api/v1/billing/checkout",
        headers=headers,
        json={"plan_code": plan_code, "interval": "month"},
    )
    assert response.status_code == 502, response.text
    assert response.json()["detail"] == "Could not create subscription checkout"

    check = SessionLocal()
    try:
        tenant = check.query(Tenant).filter(Tenant.slug.like("billing-%")).filter(
            Tenant.id == check.query(User.tenant_id).filter(User.email == email).scalar_subquery()
        ).one()
        subscription = check.query(SaaSSubscription).filter(
            SaaSSubscription.tenant_id == tenant.id
        ).one()
        assert subscription.status == "incomplete"
        assert subscription.checkout_session_id is None
    finally:
        check.close()

    def retry_checkout(**kwargs):
        attempts.append(kwargs)
        return type("StripeCheckoutSession", (), {
            "id": "cs_retry_success", "url": "https://checkout.stripe.test/session"
        })()

    monkeypatch.setattr(stripe.checkout.Session, "create", retry_checkout)
    retry = client.post(
        "/api/v1/billing/checkout",
        headers=headers,
        json={"plan_code": plan_code, "interval": "month"},
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["checkout_url"] == "https://checkout.stripe.test/session"
    assert len(attempts) == 2
    assert attempts[0]["idempotency_key"] == attempts[1]["idempotency_key"]


def test_expired_checkout_webhook_respects_event_order(client, monkeypatch):
    import stripe
    from app.config.settings import settings

    db = SessionLocal()
    try:
        tenant = _tenant(db)
        plan = SaaSPlan(
            code=f"webhook-{uuid4().hex[:8]}", name="Webhook Plan",
            currency="USD", monthly_price_cents=1900, yearly_price_cents=19000,
            features=[], is_active=True,
        )
        db.add(plan)
        db.flush()
        subscription = SaaSSubscription(
            tenant_id=tenant.id, plan_id=plan.id, provider="stripe",
            status="incomplete", billing_interval="month",
            plan_code_snapshot=plan.code, plan_name_snapshot=plan.name,
            currency="USD", unit_amount_cents=1900, last_event_created=200,
        )
        db.add(subscription)
        db.commit()
        subscription_id = subscription.id
    finally:
        db.close()

    monkeypatch.setattr(settings, "STRIPE_SAAS_WEBHOOK_SECRET", "whsec_test")
    event = {
        "id": f"evt_old_{uuid4().hex}",
        "type": "checkout.session.expired",
        "created": 100,
        "data": {"object": {"metadata": {"saas_subscription_id": str(subscription_id)}}},
    }
    monkeypatch.setattr(stripe.Webhook, "construct_event", lambda **kwargs: event)
    response = client.post(
        "/api/v1/billing/webhook/stripe",
        content=b"{}",
        headers={"Stripe-Signature": "test-signature"},
    )
    assert response.status_code == 200, response.text

    check = SessionLocal()
    try:
        subscription = check.get(SaaSSubscription, subscription_id)
        assert subscription.status == "incomplete"
        assert subscription.last_event_created == 200
    finally:
        check.close()

    event = {
        "id": f"evt_new_{uuid4().hex}",
        "type": "checkout.session.expired",
        "created": 300,
        "data": {"object": {"metadata": {"saas_subscription_id": str(subscription_id)}}},
    }
    response = client.post(
        "/api/v1/billing/webhook/stripe",
        content=b"{}",
        headers={"Stripe-Signature": "test-signature"},
    )
    assert response.status_code == 200, response.text

    check = SessionLocal()
    try:
        subscription = check.get(SaaSSubscription, subscription_id)
        assert subscription.status == "incomplete_expired"
        assert subscription.last_event_created == 300
    finally:
        check.close()


def test_paid_clinic_admin_can_change_plan_with_proration(client, monkeypatch):
    import stripe
    from app.config.settings import settings

    email = f"billing-plan-change-{uuid4().hex}@clinic.app"
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        current = SaaSPlan(
            code=f"current-{uuid4().hex[:8]}", name="Current",
            currency="USD", monthly_price_cents=2900, yearly_price_cents=29000,
            max_staff=5, max_doctors=3, max_patients=500,
            max_appointments_month=1000, features=[], is_active=True,
        )
        target = SaaSPlan(
            code=f"target-{uuid4().hex[:8]}", name="Target",
            currency="USD", monthly_price_cents=4900, yearly_price_cents=49000,
            max_staff=20, max_doctors=10, max_patients=2000,
            max_appointments_month=5000, features=[], is_active=True,
        )
        user = User(
            email=email, full_name="Plan Change Admin",
            hashed_password=hash_password("PlanChangePassword123!"),
            role="admin", tenant_id=tenant.id, is_active=True, email_verified=True,
        )
        db.add_all([current, target, user])
        db.flush()
        subscription = SaaSSubscription(
            tenant_id=tenant.id, plan_id=current.id, provider="stripe",
            provider_subscription_id=f"sub_{uuid4().hex}",
            status="active", billing_interval="month",
            plan_code_snapshot=current.code, plan_name_snapshot=current.name,
            currency="USD", unit_amount_cents=2900,
        )
        db.add(subscription)
        db.commit()
        target_code = target.code
    finally:
        db.close()

    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": "PlanChangePassword123!",
    })
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_plan_change")
    monkeypatch.setattr(
        stripe.Subscription, "retrieve",
        lambda *args, **kwargs: {"items": {"data": [
            {"id": "si_existing", "price": {"product": "prod_clinix"}}
        ]}},
    )
    monkeypatch.setattr(stripe.Price, "create", lambda **kwargs: type("StripePrice", (), {"id": "price_new"})())
    calls = {}

    def modify(subscription_id, **kwargs):
        calls["subscription_id"] = subscription_id
        calls.update(kwargs)
        return {"status": "active", "cancel_at_period_end": False}

    monkeypatch.setattr(stripe.Subscription, "modify", modify)

    response = client.post(
        "/api/v1/billing/change-plan",
        headers=headers,
        json={"plan_code": target_code, "interval": "year"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["plan_code"] == target_code
    assert body["billing_interval"] == "year"
    assert body["unit_amount_cents"] == 49000
    assert body["proration_behavior"] == "create_prorations"
    assert calls["items"] == [{"id": "si_existing", "price": "price_new"}]
    assert calls["proration_behavior"] == "create_prorations"

    check = SessionLocal()
    try:
        saved = check.query(SaaSSubscription).filter(
            SaaSSubscription.provider_subscription_id == calls["subscription_id"]
        ).one()
        assert saved.plan_code_snapshot == target_code
        assert saved.plan_name_snapshot == "Target"
        assert saved.billing_interval == "year"
        assert saved.unit_amount_cents == 49000
    finally:
        check.close()


def test_plan_change_rejects_target_limits_below_current_usage(client, monkeypatch):
    email = f"billing-plan-limit-{uuid4().hex}@clinic.app"
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        current = SaaSPlan(
            code=f"current-{uuid4().hex[:8]}", name="Current",
            currency="USD", monthly_price_cents=2900, yearly_price_cents=29000,
            max_staff=10, max_doctors=5, max_patients=500,
            max_appointments_month=1000, features=[], is_active=True,
        )
        target = SaaSPlan(
            code=f"tiny-{uuid4().hex[:8]}", name="Tiny",
            currency="USD", monthly_price_cents=1900, yearly_price_cents=19000,
            max_staff=1, max_doctors=1, max_patients=1,
            max_appointments_month=1, features=[], is_active=True,
        )
        user = User(
            email=email, full_name="Limit Admin",
            hashed_password=hash_password("LimitAdminPassword123!"),
            role="admin", tenant_id=tenant.id, is_active=True, email_verified=True,
        )
        extra = User(
            email=f"extra-{uuid4().hex}@clinic.app", full_name="Extra Staff",
            hashed_password="unused", role="receptionist", tenant_id=tenant.id,
            is_active=True,
        )
        db.add_all([current, target, user, extra])
        db.flush()
        db.add(SaaSSubscription(
            tenant_id=tenant.id, plan_id=current.id, provider="stripe",
            provider_subscription_id=f"sub_{uuid4().hex}",
            status="active", billing_interval="month",
            plan_code_snapshot=current.code, plan_name_snapshot=current.name,
            currency="USD", unit_amount_cents=2900,
        ))
        db.commit()
        target_code = target.code
    finally:
        db.close()

    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": "LimitAdminPassword123!",
    })
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = client.post(
        "/api/v1/billing/change-plan",
        headers=headers,
        json={"plan_code": target_code, "interval": "month"},
    )
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "plan_limit_conflict"
    assert any(item["metric"] == "staff" for item in response.json()["detail"]["conflicts"])


def test_stripe_webhook_payment_retry_duplicate_and_out_of_order_events(client, monkeypatch):
    import stripe
    from app.config.settings import settings
    from app.models import SaaSInvoice

    db = SessionLocal()
    try:
        tenant = _tenant(db)
        plan = SaaSPlan(
            code=f"webhook-lifecycle-{uuid4().hex[:8]}", name="Lifecycle Plan",
            currency="USD", monthly_price_cents=3900, yearly_price_cents=39000,
            max_staff=10, max_doctors=5, max_patients=1000,
            max_appointments_month=2000, features=[], is_active=True,
        )
        db.add(plan)
        db.flush()
        subscription = SaaSSubscription(
            tenant_id=tenant.id, plan_id=plan.id, provider="stripe",
            provider_subscription_id=f"sub_{uuid4().hex}",
            status="active", billing_interval="month",
            plan_code_snapshot=plan.code, plan_name_snapshot=plan.name,
            currency="USD", unit_amount_cents=3900, last_event_created=100,
        )
        db.add(subscription)
        db.commit()
        subscription_id = subscription.id
        stripe_subscription_id = subscription.provider_subscription_id
        tenant_id = tenant.id
        plan_code = plan.code
    finally:
        db.close()

    monkeypatch.setattr(settings, "STRIPE_SAAS_WEBHOOK_SECRET", "whsec_lifecycle_test")
    current_event = {}

    def construct_event(**kwargs):
        return current_event

    monkeypatch.setattr(stripe.Webhook, "construct_event", construct_event)

    def send(event_id, event_type, created, obj):
        current_event.clear()
        current_event.update({
            "id": event_id,
            "type": event_type,
            "created": created,
            "data": {"object": obj},
        })
        return client.post(
            "/api/v1/billing/webhook/stripe",
            content=b"{}",
            headers={"Stripe-Signature": "test-signature"},
        )

    failed_invoice = {
        "id": f"in_{uuid4().hex}", "subscription": stripe_subscription_id,
        "number": "INV-RETRY-1", "amount_due": 3900, "amount_paid": 0,
        "currency": "usd",
    }
    failed = send(f"evt_failed_{uuid4().hex}", "invoice.payment_failed", 200, failed_invoice)
    assert failed.status_code == 200, failed.text

    check = SessionLocal()
    try:
        saved = check.get(SaaSSubscription, subscription_id)
        invoice = check.query(SaaSInvoice).filter(
            SaaSInvoice.provider_invoice_id == failed_invoice["id"]
        ).one()
        assert saved.status == "past_due"
        assert invoice.status == "open"
    finally:
        check.close()

    paid = send(f"evt_paid_{uuid4().hex}", "invoice.paid", 300, {
        **failed_invoice, "amount_paid": 3900,
    })
    assert paid.status_code == 200, paid.text

    check = SessionLocal()
    try:
        saved = check.get(SaaSSubscription, subscription_id)
        invoice = check.query(SaaSInvoice).filter(
            SaaSInvoice.provider_invoice_id == failed_invoice["id"]
        ).one()
        assert saved.status == "active"
        assert saved.last_event_created == 300
        assert invoice.status == "paid"
        assert invoice.amount_paid_cents == 3900
    finally:
        check.close()

    duplicate_id = f"evt_duplicate_{uuid4().hex}"
    first = send(duplicate_id, "invoice.paid", 310, {
        **failed_invoice, "amount_paid": 3900,
    })
    duplicate = send(duplicate_id, "invoice.payment_failed", 320, failed_invoice)
    assert first.status_code == 200
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True

    stale = send(f"evt_stale_{uuid4().hex}", "invoice.payment_failed", 250, failed_invoice)
    assert stale.status_code == 200, stale.text

    check = SessionLocal()
    try:
        saved = check.get(SaaSSubscription, subscription_id)
        invoice = check.query(SaaSInvoice).filter(
            SaaSInvoice.provider_invoice_id == failed_invoice["id"]
        ).one()
        assert saved.status == "active"
        assert saved.last_event_created == 310
        assert invoice.status == "paid"
        assert invoice.last_event_created == 310
    finally:
        check.close()

    canceled = send(f"evt_canceled_{uuid4().hex}", "customer.subscription.deleted", 500, {
        "id": stripe_subscription_id, "customer": "cus_lifecycle",
        "status": "canceled", "cancel_at_period_end": False,
        "metadata": {"saas_subscription_id": str(subscription_id)},
        "items": {"data": [{
            "price": {
                "metadata": {"plan_code": plan_code},
                "unit_amount": 3900, "currency": "usd",
                "recurring": {"interval": "month"},
            }
        }]},
    })
    assert canceled.status_code == 200, canceled.text

    stale_update = send(f"evt_old_update_{uuid4().hex}", "customer.subscription.updated", 450, {
        "id": stripe_subscription_id, "status": "active",
        "metadata": {"saas_subscription_id": str(subscription_id)},
    })
    assert stale_update.status_code == 200, stale_update.text

    check = SessionLocal()
    try:
        saved = check.get(SaaSSubscription, subscription_id)
        tenant = check.get(Tenant, tenant_id)
        assert saved.status == "canceled"
        assert saved.last_event_created == 500
        assert tenant.plan == "starter"
    finally:
        check.close()
