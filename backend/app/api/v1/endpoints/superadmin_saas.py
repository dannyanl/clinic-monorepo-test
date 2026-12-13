from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import require_superadmin
from app.database.database import get_db
from app.models import SaaSInvoice, SaaSPlan, SaaSSubscription, SaaSUsageCounter, Tenant

router = APIRouter(dependencies=[Depends(require_superadmin)])
ENTITLED = ("active", "trialing", "past_due")


def _money_by_currency(rows):
    totals = {}
    for currency, cents in rows:
        code = (currency or "USD").upper()
        totals[code] = round((totals.get(code, 0) + int(cents or 0)) / 100, 2)
    return totals


@router.get("/overview")
def saas_overview(db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    active = db.query(SaaSSubscription).filter(SaaSSubscription.status.in_(ENTITLED)).all()
    mrr_rows = []
    for sub in active:
        price = sub.plan.monthly_price_cents if sub.billing_interval == "month" else (
            round(sub.plan.yearly_price_cents / 12) if sub.plan.yearly_price_cents is not None else None
        )
        if price is not None:
            mrr_rows.append((sub.plan.currency, price))
    mrr = {}
    for currency, cents in mrr_rows:
        code = (currency or "USD").upper()
        mrr[code] = mrr.get(code, 0) + int(cents or 0)
    mrr = {key: round(value / 100, 2) for key, value in mrr.items()}
    active_count = len(active)
    canceled_30d = db.query(func.count(SaaSSubscription.id)).filter(
        SaaSSubscription.status == "canceled",
        SaaSSubscription.canceled_at >= now - timedelta(days=30),
    ).scalar() or 0
    tenants_total = db.query(func.count(Tenant.id)).scalar() or 0
    tenants_active = db.query(func.count(Tenant.id)).filter(Tenant.status == "active").scalar() or 0
    invoice_rows = db.query(SaaSInvoice.currency, func.sum(SaaSInvoice.amount_paid_cents)).filter(
        SaaSInvoice.status == "paid",
        SaaSInvoice.paid_at >= now - timedelta(days=30),
    ).group_by(SaaSInvoice.currency).all()
    return {
        "tenants_total": int(tenants_total),
        "tenants_active": int(tenants_active),
        "subscriptions_active": active_count,
        "subscriptions_trialing": sum(1 for item in active if item.status == "trialing"),
        "subscriptions_past_due": sum(1 for item in active if item.status == "past_due"),
        "subscriptions_canceled_30d": int(canceled_30d),
        "mrr_by_currency": mrr,
        "arr_by_currency": {key: round(value * 12, 2) for key, value in mrr.items()},
        "collected_30d_by_currency": _money_by_currency(invoice_rows),
        "currency_note": "Amounts are grouped by currency and are not converted.",
    }


@router.get("/subscriptions")
def saas_subscriptions(
    status: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(SaaSSubscription, Tenant, SaaSPlan).join(
        Tenant, Tenant.id == SaaSSubscription.tenant_id
    ).join(SaaSPlan, SaaSPlan.id == SaaSSubscription.plan_id)
    if status:
        query = query.filter(SaaSSubscription.status == status)
    total = query.count()
    rows = query.order_by(SaaSSubscription.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "items": [{
            "id": sub.id,
            "tenant_id": tenant.id,
            "tenant_name": tenant.name,
            "tenant_slug": tenant.slug,
            "tenant_status": tenant.status,
            "plan_code": plan.code,
            "plan_name": plan.name,
            "status": sub.status,
            "billing_interval": sub.billing_interval,
            "currency": plan.currency,
            "monthly_price_cents": plan.monthly_price_cents,
            "yearly_price_cents": plan.yearly_price_cents,
            "current_period_end": sub.current_period_end.isoformat() if sub.current_period_end else None,
            "cancel_at_period_end": bool(sub.cancel_at_period_end),
            "created_at": sub.created_at.isoformat() if sub.created_at else None,
        } for sub, tenant, plan in rows],
    }


@router.get("/invoices")
def saas_invoices(
    status: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(SaaSInvoice, Tenant).join(Tenant, Tenant.id == SaaSInvoice.tenant_id)
    if status:
        query = query.filter(SaaSInvoice.status == status)
    total = query.count()
    rows = query.order_by(SaaSInvoice.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "items": [{
            "id": invoice.id,
            "tenant_name": tenant.name,
            "tenant_slug": tenant.slug,
            "invoice_number": invoice.invoice_number,
            "status": invoice.status,
            "amount_due_cents": invoice.amount_due_cents,
            "amount_paid_cents": invoice.amount_paid_cents,
            "currency": invoice.currency,
            "hosted_invoice_url": invoice.hosted_invoice_url,
            "invoice_pdf_url": invoice.invoice_pdf_url,
            "due_at": invoice.due_at.isoformat() if invoice.due_at else None,
            "paid_at": invoice.paid_at.isoformat() if invoice.paid_at else None,
            "created_at": invoice.created_at.isoformat() if invoice.created_at else None,
        } for invoice, tenant in rows],
    }


@router.get("/usage")
def saas_usage(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(SaaSUsageCounter, Tenant).join(
        Tenant, Tenant.id == SaaSUsageCounter.tenant_id
    )
    total = query.count()
    rows = query.order_by(SaaSUsageCounter.period_start.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "items": [{
            "tenant_id": tenant.id,
            "tenant_name": tenant.name,
            "tenant_slug": tenant.slug,
            "metric": counter.metric,
            "quantity": counter.quantity,
            "period_start": counter.period_start.isoformat(),
            "period_end": counter.period_end.isoformat(),
        } for counter, tenant in rows],
    }
