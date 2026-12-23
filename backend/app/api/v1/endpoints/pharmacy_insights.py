"""Tenant-scoped pharmacy intelligence and audit reporting.

The dashboard deliberately exposes operational aggregates only. Patient identifiers,
contact data, and clinical notes are never returned by these endpoints.
"""
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.database.database import get_db
from app.models import (
    PharmacyBatch, PharmacyProduct, PharmacySale,
    PharmacySaleReturn, PharmacyWarehouse, PHIAccessLog, User,
)

router = APIRouter()
PHARMACY_READ = Depends(require_permission("pharmacy_pos", "read", "admin", "pharmacist"))
ADMIN_READ = Depends(require_permission("admin", "read", "admin"))


def _tenant_id(user: User) -> int:
    if not user or user.tenant_id is None:
        raise HTTPException(403, "An active clinic context is required")
    return user.tenant_id


def _decimal(value) -> Decimal:
    return Decimal(str(value or 0))


@router.get("/dashboard", dependencies=[PHARMACY_READ])
def pharmacy_dashboard(
    request: Request,
    days: int = Query(default=30, ge=1, le=90),
    warehouse_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Return tenant-scoped stock risk and OTC sales aggregates."""
    tenant_id = _tenant_id(user)
    today = date.today()
    expiry_30 = today + timedelta(days=30)
    if warehouse_id is not None:
        warehouse = db.query(PharmacyWarehouse.id).filter(
            PharmacyWarehouse.id == warehouse_id,
            PharmacyWarehouse.tenant_id == tenant_id,
        ).first()
        if warehouse is None:
            raise HTTPException(404, "Warehouse not found")
    stock_query = (
        db.query(
            PharmacyProduct.id.label("product_id"),
            PharmacyProduct.sku,
            PharmacyProduct.name,
            func.coalesce(func.sum(PharmacyBatch.quantity), 0).label("on_hand"),
            func.coalesce(
                func.sum(case((PharmacyBatch.expires_on < today, PharmacyBatch.quantity), else_=0)), 0
            ).label("expired"),
            func.coalesce(
                func.sum(case((
                    (PharmacyBatch.expires_on >= today) & (PharmacyBatch.expires_on <= expiry_30),
                    PharmacyBatch.quantity,
                ), else_=0)), 0
            ).label("expiring_30d"),
            func.min(case((PharmacyBatch.expires_on >= today, PharmacyBatch.expires_on), else_=None)).label("next_expiry"),
        )
        .join(PharmacyBatch, PharmacyBatch.product_id == PharmacyProduct.id)
        .join(
            PharmacyWarehouse,
            (PharmacyBatch.warehouse_id == PharmacyWarehouse.id)
            & (PharmacyWarehouse.tenant_id == tenant_id),
        )
        .filter(
            PharmacyProduct.tenant_id == tenant_id,
            PharmacyBatch.tenant_id == tenant_id,
            PharmacyBatch.quantity > 0,
        )
    )
    if warehouse_id is not None:
        stock_query = stock_query.filter(PharmacyBatch.warehouse_id == warehouse_id)
    stock_rows = stock_query.group_by(
        PharmacyProduct.id, PharmacyProduct.sku, PharmacyProduct.name
    ).order_by(PharmacyProduct.name.asc()).all()

    stock = []
    expired_units = Decimal("0")
    expiring_units = Decimal("0")
    on_hand_units = Decimal("0")
    for row in stock_rows:
        on_hand = _decimal(row.on_hand)
        expired = _decimal(row.expired)
        expiring = _decimal(row.expiring_30d)
        on_hand_units += on_hand
        expired_units += expired
        expiring_units += expiring
        if expired > 0 or expiring > 0:
            stock.append({
                "product_id": row.product_id,
                "sku": row.sku,
                "name": row.name,
                "on_hand": str(on_hand),
                "expired_quantity": str(expired),
                "expiring_30d_quantity": str(expiring),
                "next_expiry": row.next_expiry.isoformat() if row.next_expiry else None,
                "severity": "expired" if expired > 0 else "expiring_soon",
            })

    date_from = today - timedelta(days=days - 1)
    sales_query = (
        db.query(
            PharmacySale.currency,
            func.count(PharmacySale.id).label("sale_count"),
            func.coalesce(func.sum(PharmacySale.total), 0).label("gross_sales"),
        )
        .filter(
            PharmacySale.tenant_id == tenant_id,
            PharmacySale.status != "void",
            func.date(PharmacySale.created_at) >= date_from,
            func.date(PharmacySale.created_at) <= today,
        )
        .group_by(PharmacySale.currency)
        .order_by(PharmacySale.currency.asc())
    )
    if warehouse_id is not None:
        sales_query = sales_query.filter(PharmacySale.warehouse_id == warehouse_id)
    sales_rows = sales_query.all()

    refunds_query = (
        db.query(
            PharmacySale.currency,
            func.coalesce(func.sum(PharmacySaleReturn.refund_total), 0).label("refunds"),
        )
        .join(PharmacySale, PharmacySale.id == PharmacySaleReturn.sale_id)
        .filter(
            PharmacySaleReturn.tenant_id == tenant_id,
            PharmacySale.tenant_id == tenant_id,
            func.date(PharmacySaleReturn.created_at) >= date_from,
            func.date(PharmacySaleReturn.created_at) <= today,
        )
        .group_by(PharmacySale.currency)
    )
    if warehouse_id is not None:
        refunds_query = refunds_query.filter(PharmacySale.warehouse_id == warehouse_id)
    refunds_rows = refunds_query.all()
    refunds = {row.currency: _decimal(row.refunds) for row in refunds_rows}
    sales_by_currency = {row.currency: row for row in sales_rows}
    sales = []
    for currency in sorted(set(sales_by_currency) | set(refunds)):
        row = sales_by_currency.get(currency)
        gross = _decimal(row.gross_sales) if row else Decimal("0")
        returned = refunds.get(currency, Decimal("0"))
        sales.append({
            "currency": currency,
            "sale_count": int(row.sale_count) if row else 0,
            "gross_sales": str(gross),
            "refunds": str(returned),
            "net_sales": str(gross - returned),
        })

    log_activity(
        db, user_id=user.id, action="pharmacy.insights.dashboard.read",
        entity="pharmacy_dashboard", metadata={"days": days, "warehouse_id": warehouse_id},
        request=request,
    )
    return {
        "period_days": days,
        "date_from": date_from.isoformat(),
        "date_to": today.isoformat(),
        "stock": {
            "products_with_batches": len(stock_rows),
            "on_hand_units": str(on_hand_units),
            "expired_units": str(expired_units),
            "expiring_30d_units": str(expiring_units),
            "at_risk_products": stock,
        },
        "sales_by_currency": sales,
        "limitations": [
            "Stock risk is based on recorded batches and expiry dates; products without batches are not included.",
            "No reorder threshold is configured, so this report does not claim to identify low stock.",
            "Sales are operational pharmacy receipts, not certified fiscal invoices.",
        ],
    }


@router.get("/audit", dependencies=[ADMIN_READ])
def pharmacy_audit_summary(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Admin-only view of patient-linked pharmacy PHI access events, without PHI payload."""
    tenant_id = _tenant_id(user)
    resources = (
        "pharmacy_sale",
        "pharmacy_sale_return",
        "pharmacy_prescription",
        "pharmacy_prescription_review",
        "pharmacy_prescription_reviews",
        "pharmacy_dispense",
        "pharmacy_dispense_history",
        "pharmacy_medication_administration",
    )
    query = db.query(PHIAccessLog).filter(
        PHIAccessLog.tenant_id == tenant_id,
        PHIAccessLog.resource.in_(resources),
    )
    total = query.count()
    rows = query.order_by(PHIAccessLog.created_at.desc(), PHIAccessLog.id.desc()).limit(limit).all()
    log_activity(
        db, user_id=user.id, action="pharmacy.insights.audit.read",
        entity="pharmacy_phi_audit", metadata={"returned": len(rows), "total": total},
        request=request,
    )
    return {
        "total": total,
        "events": [
            {
                "id": row.id,
                "user_id": row.user_id,
                "action": row.action,
                "resource": row.resource,
                "resource_id": row.resource_id,
                "created_at": row.created_at,
            }
            for row in rows
        ],
        "privacy": "Patient identifiers, free-text purpose, IP addresses, user agents, and clinical content are intentionally omitted.",
    }
