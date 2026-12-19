from datetime import datetime, timezone
import json
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_superadmin
from app.config.settings import settings
from app.database.database import get_db
from app.models import ActivityLog, SaaSInvoice, SaaSPlan, SaaSSubscription, Tenant, User, WebhookEvent
from app.services.saas_billing_service import get_tenant_plan, get_usage_snapshot

router = APIRouter()


def _clinic_admin(me: User) -> int:
    if me.role != "admin" or not me.tenant_id:
        raise HTTPException(403, "Clinic administrator required")
    return me.tenant_id


def _plan_out(plan: SaaSPlan) -> dict:
    return {
        "id": plan.id, "code": plan.code, "name": plan.name,
        "description": plan.description, "currency": plan.currency,
        "monthly_price_cents": plan.monthly_price_cents,
        "yearly_price_cents": plan.yearly_price_cents,
        "max_staff": plan.max_staff, "max_doctors": plan.max_doctors,
        "max_patients": plan.max_patients,
        "max_appointments_month": plan.max_appointments_month,
        "features": plan.features or [], "is_active": plan.is_active,
        "available_monthly": plan.monthly_price_cents is not None,
        "available_yearly": plan.yearly_price_cents is not None,
    }


class PlanCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(min_length=2, max_length=100)
    description: str | None = None
    currency: str = Field(default="USD", pattern=r"^[A-Za-z]{3}$")
    monthly_price_cents: int | None = Field(default=None, ge=0)
    yearly_price_cents: int | None = Field(default=None, ge=0)
    max_staff: int | None = Field(default=None, ge=1)
    max_doctors: int | None = Field(default=None, ge=1)
    max_patients: int | None = Field(default=None, ge=1)
    max_appointments_month: int | None = Field(default=None, ge=1)
    features: list[str] = Field(default_factory=list)
    is_active: bool = True
    sort_order: int = 0

    @model_validator(mode="after")
    def validate_currency(self):
        self.currency = self.currency.upper()
        return self


class PlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    monthly_price_cents: int | None = Field(default=None, ge=0)
    yearly_price_cents: int | None = Field(default=None, ge=0)
    max_staff: int | None = Field(default=None, ge=1)
    max_doctors: int | None = Field(default=None, ge=1)
    max_patients: int | None = Field(default=None, ge=1)
    max_appointments_month: int | None = Field(default=None, ge=1)
    features: list[str] | None = None
    is_active: bool | None = None
    sort_order: int | None = None


class CheckoutRequest(BaseModel):
    plan_code: str = Field(min_length=2, max_length=32)
    interval: Literal["month", "year"]


class ChangePlanRequest(BaseModel):
    plan_code: str = Field(min_length=2, max_length=32)
    interval: Literal["month", "year"]


def _active_subscription(db: Session, tenant_id: int):
    return (
        db.query(SaaSSubscription)
        .filter(
            SaaSSubscription.tenant_id == tenant_id,
            SaaSSubscription.status.in_(["incomplete", "trialing", "active", "past_due", "unpaid"]),
        )
        .order_by(SaaSSubscription.created_at.desc())
        .first()
    )


@router.get("/plans")
def list_public_plans(db: Session = Depends(get_db)):
    plans = db.query(SaaSPlan).filter(SaaSPlan.is_active.is_(True)).order_by(
        SaaSPlan.sort_order.asc(), SaaSPlan.id.asc()
    ).all()
    return [_plan_out(plan) for plan in plans]


@router.get("/subscription")
def current_subscription(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant_id = _clinic_admin(me)
    subscription = _active_subscription(db, tenant_id)
    tenant = db.get(Tenant, tenant_id)
    plan = subscription.plan if subscription else get_tenant_plan(db, tenant)
    plan_data = _plan_out(plan) if plan else None
    if subscription and plan_data:
        plan_data["code"] = subscription.plan_code_snapshot or plan.code
        plan_data["name"] = subscription.plan_name_snapshot or plan.name
        plan_data["currency"] = subscription.currency or plan.currency
        if subscription.unit_amount_cents is not None:
            if subscription.billing_interval == "year":
                plan_data["yearly_price_cents"] = subscription.unit_amount_cents
            else:
                plan_data["monthly_price_cents"] = subscription.unit_amount_cents
    return {
        "subscription": {
            "id": subscription.id, "status": subscription.status,
            "billing_interval": subscription.billing_interval,
            "plan_code": subscription.plan_code_snapshot or subscription.plan.code,
            "plan_name": subscription.plan_name_snapshot or subscription.plan.name,
            "currency": subscription.currency or subscription.plan.currency,
            "unit_amount_cents": subscription.unit_amount_cents,
            "current_period_start": subscription.current_period_start,
            "current_period_end": subscription.current_period_end,
            "cancel_at_period_end": subscription.cancel_at_period_end,
            "trial_ends_at": subscription.trial_ends_at,
            "can_cancel": bool(subscription.provider_subscription_id),
        } if subscription else None,
        "plan": plan_data,
    }


@router.get("/usage")
def current_usage(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant_id = _clinic_admin(me)
    tenant = db.get(Tenant, tenant_id)
    plan = get_tenant_plan(db, tenant)
    usage = get_usage_snapshot(db, tenant_id)
    return {
        "plan": plan.code if plan else tenant.plan,
        "usage": usage,
        "limits": {
            "staff": plan.max_staff if plan else None,
            "doctors": plan.max_doctors if plan else None,
            "patients": plan.max_patients if plan else None,
            "appointments_month": plan.max_appointments_month if plan else None,
        },
    }


@router.get("/invoices")
def list_invoices(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant_id = _clinic_admin(me)
    rows = db.query(SaaSInvoice).filter(SaaSInvoice.tenant_id == tenant_id).order_by(
        SaaSInvoice.created_at.desc()
    ).limit(100).all()
    return [{
        "id": row.id, "invoice_number": row.invoice_number, "status": row.status,
        "amount_due_cents": row.amount_due_cents, "amount_paid_cents": row.amount_paid_cents,
        "currency": row.currency, "hosted_invoice_url": row.hosted_invoice_url,
        "invoice_pdf_url": row.invoice_pdf_url, "period_start": row.period_start,
        "period_end": row.period_end, "due_at": row.due_at, "paid_at": row.paid_at,
        "created_at": row.created_at,
    } for row in rows]


@router.post("/checkout")
def create_checkout(
    payload: CheckoutRequest,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant_id = _clinic_admin(me)
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).with_for_update().first()
    if not tenant or tenant.status != "active":
        raise HTTPException(403, "Active clinic required")
    existing = _active_subscription(db, tenant_id)
    plan = db.query(SaaSPlan).filter(
        SaaSPlan.code == payload.plan_code, SaaSPlan.is_active.is_(True)
    ).first()
    if not plan:
        raise HTTPException(404, "Plan not found")
    amount = plan.monthly_price_cents if payload.interval == "month" else plan.yearly_price_cents
    if amount is None:
        raise HTTPException(409, "This plan is not configured for online purchase yet")

    if existing and existing.status == "incomplete" and not existing.provider_subscription_id and (
        existing.plan_code_snapshot != plan.code or existing.billing_interval != payload.interval
    ):
        raise HTTPException(409, "Retry the pending checkout with the same plan and billing interval")

    if existing and (
        existing.provider_subscription_id
        or existing.status not in {"incomplete", "active", "trialing"}
        or (
            existing.status in {"active", "trialing"}
            and existing.plan.monthly_price_cents != 0
        )
    ):
        raise HTTPException(409, "A paid subscription already exists; manage it through the billing portal")

    subscription = existing or SaaSSubscription(
        tenant_id=tenant_id, plan_id=plan.id, billing_interval=payload.interval,
        provider="stripe", status="incomplete",
    )
    subscription.plan_id = plan.id
    subscription.billing_interval = payload.interval
    subscription.plan_code_snapshot = plan.code
    subscription.plan_name_snapshot = plan.name
    subscription.currency = plan.currency.upper()
    subscription.unit_amount_cents = amount
    if amount == 0:
        subscription.status = "active"
        tenant.plan = plan.code
        db.add(subscription)
        db.commit()
        db.refresh(subscription)
        return {"subscription_id": subscription.id, "status": subscription.status, "checkout_url": None}

    if not settings.STRIPE_SECRET_KEY:
        db.rollback()
        raise HTTPException(503, "SaaS billing provider is not configured")

    # Persist the local subscription before contacting Stripe so a fast webhook
    # can always resolve the metadata ID, even if it arrives before Checkout returns.
    subscription.status = "incomplete"
    db.add(subscription)
    db.commit()
    db.refresh(subscription)
    subscription_id = subscription.id
    try:
        import stripe
        stripe.api_key = settings.STRIPE_SECRET_KEY
        session = stripe.checkout.Session.create(
            mode="subscription",
            line_items=[{
                "price_data": {
                    "currency": plan.currency.lower(),
                    "unit_amount": amount,
                    "recurring": {"interval": payload.interval},
                    "product_data": {"name": f"{settings.BRAND_NAME} — {plan.name}"},
                },
                "quantity": 1,
            }],
            customer_email=tenant.contact_email,
            success_url=f"{settings.PUBLIC_FRONTEND_URL.rstrip('/')}/billing?checkout=success",
            cancel_url=f"{settings.PUBLIC_FRONTEND_URL.rstrip('/')}/billing?checkout=cancelled",
            metadata={
                "saas_subscription_id": str(subscription_id),
                "tenant_id": str(tenant_id),
                "plan_code": plan.code,
            },
            subscription_data={"metadata": {
                "saas_subscription_id": str(subscription_id),
                "tenant_id": str(tenant_id),
                "plan_code": plan.code,
            }},
            idempotency_key=f"saas-checkout-{subscription_id}",
        )
        if not session.id or not session.url:
            raise ValueError("Stripe did not return a checkout session")
        subscription = db.get(SaaSSubscription, subscription_id)
        subscription.checkout_session_id = session.id
        db.commit()
        return {"subscription_id": subscription.id, "status": subscription.status, "checkout_url": session.url}
    except Exception as exc:
        db.rollback()
        # A failed API request does not prove that Checkout expired: Stripe may
        # have created the session before the network error. Keep the local
        # subscription incomplete so a retry can reuse the same idempotency key.
        from app.core.logging import log
        log.exception("saas_stripe_checkout_failed", error=str(exc))
        raise HTTPException(502, "Could not create subscription checkout") from exc


@router.post("/portal")
def create_billing_portal(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant_id = _clinic_admin(me)
    subscription = _active_subscription(db, tenant_id)
    if not subscription or not subscription.provider_customer_id:
        raise HTTPException(404, "No billing customer is available for this clinic")
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(503, "SaaS billing provider is not configured")
    try:
        import stripe
        stripe.api_key = settings.STRIPE_SECRET_KEY
        session = stripe.billing_portal.Session.create(
            customer=subscription.provider_customer_id,
            return_url=f"{settings.PUBLIC_FRONTEND_URL.rstrip('/')}/billing",
        )
        return {"url": session.url}
    except Exception as exc:
        from app.core.logging import log
        log.exception("saas_stripe_portal_failed", error=str(exc))
        raise HTTPException(502, "Could not open billing portal") from exc


@router.post("/change-plan")
def change_subscription_plan(
    payload: ChangePlanRequest,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant_id = _clinic_admin(me)
    subscription = _active_subscription(db, tenant_id)
    if subscription:
        subscription = db.query(SaaSSubscription).filter(
            SaaSSubscription.id == subscription.id
        ).with_for_update().first()
    if not subscription or not subscription.provider_subscription_id:
        raise HTTPException(409, "A paid Stripe subscription is required to change plans")
    if subscription.status not in {"active", "trialing"}:
        raise HTTPException(409, "Only active or trialing subscriptions can change plans")
    plan = db.query(SaaSPlan).filter(
        SaaSPlan.code == payload.plan_code, SaaSPlan.is_active.is_(True)
    ).first()
    if not plan:
        raise HTTPException(404, "Plan not found")
    amount = plan.monthly_price_cents if payload.interval == "month" else plan.yearly_price_cents
    if amount is None or amount <= 0:
        raise HTTPException(409, "The selected plan and interval are not available for paid subscription changes")
    if (plan.currency or "").upper() != (subscription.currency or subscription.plan.currency or "USD").upper():
        raise HTTPException(409, "Changing subscription currency requires a separate checkout")

    if subscription.plan_code_snapshot == plan.code and subscription.billing_interval == payload.interval:
        return {
            "subscription_id": subscription.id, "status": subscription.status,
            "plan_code": plan.code, "plan_name": subscription.plan_name_snapshot or plan.name,
            "billing_interval": payload.interval, "unit_amount_cents": subscription.unit_amount_cents,
            "currency": subscription.currency, "proration_behavior": "none",
        }

    transition_key = (
        f"saas-change-{subscription.id}-{subscription.plan_code_snapshot or subscription.plan.code}-"
        f"{subscription.billing_interval}-to-{plan.code}-{payload.interval}"
    )
    usage = get_usage_snapshot(db, tenant_id)
    limits = {
        "staff": plan.max_staff,
        "doctors": plan.max_doctors,
        "patients": plan.max_patients,
        "appointments_month": plan.max_appointments_month,
    }
    conflicts = [
        {"metric": metric, "used": int(usage.get(metric, 0)), "limit": limit}
        for metric, limit in limits.items()
        if limit is not None and int(usage.get(metric, 0)) > limit
    ]
    if conflicts:
        raise HTTPException(
            409,
            detail={
                "code": "plan_limit_conflict",
                "message": "The clinic's current usage exceeds the selected plan limits. Reduce usage before changing plans.",
                "conflicts": conflicts,
            },
        )

    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(503, "SaaS billing provider is not configured")

    try:
        import stripe
        stripe.api_key = settings.STRIPE_SECRET_KEY
        remote = stripe.Subscription.retrieve(
            subscription.provider_subscription_id, expand=["items.data.price"]
        )
        items = ((remote.get("items") or {}).get("data") or [])
        if not items:
            raise HTTPException(409, "Stripe subscription has no billable item to update")
        item = items[0]
        item_id = item.get("id")
        old_price = item.get("price") or {}
        product = old_price.get("product")
        product_id = product.get("id") if isinstance(product, dict) else product
        if not item_id or not product_id:
            raise HTTPException(409, "Stripe subscription item is missing its product reference")

        new_price = stripe.Price.create(
            product=product_id,
            currency=plan.currency.lower(),
            unit_amount=amount,
            recurring={"interval": payload.interval},
            metadata={"plan_code": plan.code, "tenant_id": str(tenant_id)},
            idempotency_key=f"{transition_key}-price",
        )
        updated = stripe.Subscription.modify(
            subscription.provider_subscription_id,
            items=[{"id": item_id, "price": new_price.id}],
            proration_behavior="create_prorations",
            expand=["latest_invoice.payment_intent"],
            idempotency_key=transition_key,
        )
        subscription.plan_id = plan.id
        subscription.plan_code_snapshot = plan.code
        subscription.plan_name_snapshot = plan.name
        subscription.currency = plan.currency.upper()
        subscription.unit_amount_cents = amount
        subscription.billing_interval = payload.interval
        subscription.status = str(updated.get("status") or subscription.status)
        subscription.cancel_at_period_end = bool(updated.get("cancel_at_period_end", False))
        tenant = db.get(Tenant, tenant_id)
        if tenant and subscription.status in {"active", "trialing", "past_due"}:
            tenant.plan = plan.code
        db.add(ActivityLog(
            user_id=me.id, action="saas_subscription.plan_changed",
            entity="saas_subscription", entity_id=subscription.id,
            metadata_json=json.dumps({
                "plan_code": plan.code, "interval": payload.interval,
                "amount_cents": amount, "currency": plan.currency.upper(),
                "proration_behavior": "create_prorations",
            }),
        ))
        db.commit()
        return {
            "subscription_id": subscription.id,
            "status": subscription.status,
            "plan_code": subscription.plan_code_snapshot,
            "plan_name": subscription.plan_name_snapshot,
            "billing_interval": subscription.billing_interval,
            "unit_amount_cents": subscription.unit_amount_cents,
            "currency": subscription.currency,
            "proration_behavior": "create_prorations",
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        from app.core.logging import log
        log.exception("saas_subscription_plan_change_failed", error=str(exc))
        raise HTTPException(502, "Could not change subscription plan") from exc


@router.post("/cancel")
def schedule_cancellation(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant_id = _clinic_admin(me)
    subscription = _active_subscription(db, tenant_id)
    if not subscription or not subscription.provider_subscription_id:
        raise HTTPException(404, "No active paid subscription was found")
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(503, "SaaS billing provider is not configured")
    try:
        import stripe
        stripe.api_key = settings.STRIPE_SECRET_KEY
        updated = stripe.Subscription.modify(
            subscription.provider_subscription_id, cancel_at_period_end=True
        )
        subscription.cancel_at_period_end = bool(updated.get("cancel_at_period_end"))
        db.commit()
        return {"status": subscription.status, "cancel_at_period_end": subscription.cancel_at_period_end}
    except Exception as exc:
        db.rollback()
        from app.core.logging import log
        log.exception("saas_subscription_cancel_failed", error=str(exc))
        raise HTTPException(502, "Could not schedule subscription cancellation") from exc


@router.get("/admin/plans", dependencies=[Depends(require_superadmin)])
def list_admin_plans(db: Session = Depends(get_db)):
    plans = db.query(SaaSPlan).order_by(SaaSPlan.sort_order.asc(), SaaSPlan.id.asc()).all()
    return [_plan_out(plan) for plan in plans]


@router.post("/admin/plans", dependencies=[Depends(require_superadmin)], status_code=201)
def create_plan(
    payload: PlanCreate, request: Request, db: Session = Depends(get_db),
    actor: User = Depends(get_current_active_user),
):
    if db.query(SaaSPlan).filter(SaaSPlan.code == payload.code).first():
        raise HTTPException(409, "Plan code already exists")
    plan = SaaSPlan(**payload.model_dump())
    db.add(plan)
    db.flush()
    db.add(ActivityLog(
        user_id=actor.id, action="saas_plan.created", entity="saas_plan", entity_id=plan.id,
        metadata_json=json.dumps({"code": plan.code, "name": plan.name}),
        ip=request.client.host if request and request.client else None,
        user_agent=request.headers.get("user-agent") if request else None,
    ))
    db.commit()
    db.refresh(plan)
    return _plan_out(plan)


@router.patch("/admin/plans/{plan_id}", dependencies=[Depends(require_superadmin)])
def update_plan(
    plan_id: int, payload: PlanUpdate, request: Request, db: Session = Depends(get_db),
    actor: User = Depends(get_current_active_user),
):
    plan = db.get(SaaSPlan, plan_id)
    if not plan:
        raise HTTPException(404, "Plan not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        if key == "currency" and value is not None:
            value = value.upper()
        setattr(plan, key, value)
    db.add(ActivityLog(
        user_id=actor.id, action="saas_plan.updated", entity="saas_plan", entity_id=plan.id,
        metadata_json=json.dumps({"code": plan.code, "changed_fields": list(payload.model_dump(exclude_unset=True).keys())}),
        ip=request.client.host if request and request.client else None,
        user_agent=request.headers.get("user-agent") if request else None,
    ))
    db.commit()
    db.refresh(plan)
    return _plan_out(plan)


def _is_newer_stripe_event(incoming_created: int, stored_created: int | None) -> bool:
    """Reject older and same-second events because Stripe's created field has second precision."""
    return stored_created is None or incoming_created > stored_created


def _claim_billing_event(db: Session, event_id: str, event_type: str) -> bool:
    if not event_id or len(event_id) > 255:
        raise HTTPException(400, "Invalid Stripe event identifier")
    db.add(WebhookEvent(
        provider="stripe_saas", event_id=event_id, event_type=(event_type or "unknown")[:128]
    ))
    try:
        db.flush()
        return True
    except IntegrityError:
        db.rollback()
        return False


@router.post("/webhook/stripe", status_code=200)
async def stripe_saas_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: Session = Depends(get_db),
):
    if not settings.STRIPE_SAAS_WEBHOOK_SECRET or not stripe_signature:
        raise HTTPException(400, "Webhook is not configured or signature is missing")
    try:
        import stripe
        event = stripe.Webhook.construct_event(
            payload=await request.body(), sig_header=stripe_signature,
            secret=settings.STRIPE_SAAS_WEBHOOK_SECRET,
        )
    except Exception as exc:
        raise HTTPException(400, "Invalid Stripe signature") from exc

    event_id = str(event.get("id") or "")
    event_type = str(event.get("type") or "unknown")
    event_created = int(event.get("created") or 0)
    if not _claim_billing_event(db, event_id, event_type):
        return {"received": True, "duplicate": True}

    obj = (event.get("data") or {}).get("object") or {}
    if event_type == "checkout.session.expired":
        local_id = (obj.get("metadata") or {}).get("saas_subscription_id")
        subscription = db.get(SaaSSubscription, int(local_id)) if str(local_id or "").isdigit() else None
        if (
            subscription
            and subscription.status == "incomplete"
            and _is_newer_stripe_event(event_created, subscription.last_event_created)
        ):
            subscription.status = "incomplete_expired"
            subscription.last_event_created = event_created
    elif event_type == "checkout.session.completed":
        local_id = (obj.get("metadata") or {}).get("saas_subscription_id")
        subscription = db.get(SaaSSubscription, int(local_id)) if str(local_id or "").isdigit() else None
        if subscription and _is_newer_stripe_event(event_created, subscription.last_event_created):
            subscription.provider_customer_id = str(obj.get("customer") or "") or None
            subscription.provider_subscription_id = str(obj.get("subscription") or "") or None
            subscription.last_event_created = event_created
    elif event_type in {"customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"}:
        metadata = obj.get("metadata") or {}
        local_id = metadata.get("saas_subscription_id")
        subscription = db.get(SaaSSubscription, int(local_id)) if str(local_id or "").isdigit() else None
        if not subscription and obj.get("id"):
            subscription = db.query(SaaSSubscription).filter(
                SaaSSubscription.provider_subscription_id == str(obj.get("id"))
            ).first()
        if subscription and _is_newer_stripe_event(event_created, subscription.last_event_created):
            subscription.provider_customer_id = str(obj.get("customer") or subscription.provider_customer_id or "") or None
            subscription.provider_subscription_id = str(obj.get("id") or subscription.provider_subscription_id or "") or None
            remote_items = ((obj.get("items") or {}).get("data") or [])
            if remote_items:
                remote_price = remote_items[0].get("price") or {}
                price_metadata = remote_price.get("metadata") or {}
                remote_plan_code = price_metadata.get("plan_code")
                remote_plan = db.query(SaaSPlan).filter(SaaSPlan.code == remote_plan_code).first() if remote_plan_code else None
                if remote_plan:
                    subscription.plan_id = remote_plan.id
                    subscription.plan_code_snapshot = remote_plan.code
                    subscription.plan_name_snapshot = remote_plan.name
                    subscription.currency = str(remote_price.get("currency") or remote_plan.currency).upper()
                    subscription.unit_amount_cents = int(remote_price.get("unit_amount") or subscription.unit_amount_cents or 0)
                    recurring = remote_price.get("recurring") or {}
                    if recurring.get("interval") in {"month", "year"}:
                        subscription.billing_interval = recurring["interval"]
            subscription.status = str(obj.get("status") or ("canceled" if event_type.endswith("deleted") else subscription.status))
            subscription.cancel_at_period_end = bool(obj.get("cancel_at_period_end", False))
            subscription.current_period_start = datetime.fromtimestamp(obj["current_period_start"], timezone.utc) if obj.get("current_period_start") else subscription.current_period_start
            subscription.current_period_end = datetime.fromtimestamp(obj["current_period_end"], timezone.utc) if obj.get("current_period_end") else subscription.current_period_end
            subscription.trial_ends_at = datetime.fromtimestamp(obj["trial_end"], timezone.utc) if obj.get("trial_end") else None
            subscription.canceled_at = datetime.fromtimestamp(obj["canceled_at"], timezone.utc) if obj.get("canceled_at") else None
            subscription.last_event_created = event_created
            tenant = db.get(Tenant, subscription.tenant_id)
            if tenant and subscription.status in {"active", "trialing", "past_due"}:
                tenant.plan = subscription.plan.code
            elif tenant and subscription.status in {"canceled", "unpaid", "incomplete_expired"}:
                tenant.plan = "starter"
    elif event_type in {
        "invoice.finalized", "invoice.paid", "invoice.payment_failed",
        "invoice.payment_action_required", "invoice.voided",
        "invoice.marked_uncollectible",
    }:
        stripe_sub_id = obj.get("subscription")
        subscription = db.query(SaaSSubscription).filter(
            SaaSSubscription.provider_subscription_id == str(stripe_sub_id or "")
        ).first()
        if subscription:
            paid = event_type == "invoice.paid"
            failed = event_type in {"invoice.payment_failed", "invoice.payment_action_required"}
            if _is_newer_stripe_event(event_created, subscription.last_event_created):
                if paid:
                    subscription.status = "active"
                elif failed:
                    subscription.status = "past_due"
                subscription.last_event_created = event_created

            invoice_id = str(obj.get("id") or "")
            if invoice_id:
                invoice = db.query(SaaSInvoice).filter(SaaSInvoice.provider_invoice_id == invoice_id).first()
                if not invoice:
                    invoice = SaaSInvoice(
                        tenant_id=subscription.tenant_id,
                        subscription_id=subscription.id,
                        provider_invoice_id=invoice_id,
                        invoice_number=obj.get("number"),
                        status="paid" if paid else "void" if event_type == "invoice.voided" else "uncollectible" if event_type == "invoice.marked_uncollectible" else "open",
                        amount_due_cents=int(obj.get("amount_due") or 0),
                        amount_paid_cents=int(obj.get("amount_paid") or 0),
                        currency=str(obj.get("currency") or subscription.currency or subscription.plan.currency).upper(),
                        hosted_invoice_url=obj.get("hosted_invoice_url"),
                        invoice_pdf_url=obj.get("invoice_pdf"),
                        period_start=datetime.fromtimestamp(obj["period_start"], timezone.utc) if obj.get("period_start") else None,
                        period_end=datetime.fromtimestamp(obj["period_end"], timezone.utc) if obj.get("period_end") else None,
                        due_at=datetime.fromtimestamp(obj["due_date"], timezone.utc) if obj.get("due_date") else None,
                        paid_at=datetime.now(timezone.utc) if paid else None,
                        last_event_created=event_created,
                    )
                    db.add(invoice)
                elif _is_newer_stripe_event(event_created, invoice.last_event_created):
                    invoice.status = "paid" if paid else "void" if event_type == "invoice.voided" else "uncollectible" if event_type == "invoice.marked_uncollectible" else "open"
                    invoice.amount_due_cents = int(obj.get("amount_due") or 0)
                    invoice.amount_paid_cents = int(obj.get("amount_paid") or 0)
                    invoice.paid_at = datetime.now(timezone.utc) if paid else None
                    invoice.last_event_created = event_created
    db.commit()
    return {"received": True}
