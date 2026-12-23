"""Tenant-isolated batch inventory, procurement and warehouse operations."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.database.database import get_db
from app.models import PharmacyProduct, User
from app.models.pharmacy_inventory import (
    PharmacyWarehouse, PharmacySupplier, PharmacyBatch, PharmacyStockMovement,
    PharmacyPurchaseOrder, PharmacyPurchaseOrderLine, PharmacyTransfer, PharmacyTransferLine,
)

router = APIRouter()
READ = Depends(require_permission("pharmacy_inventory", "read", "admin", "pharmacist"))
WRITE = Depends(require_permission("pharmacy_inventory", "write", "admin", "pharmacist"))


def _tenant(user: User):
    if user.tenant_id is None:
        raise HTTPException(403, "An active clinic context is required")
    return user.tenant_id


def _audit(db, user, request, action, entity, entity_id, metadata=None):
    log_activity(db, user_id=user.id, action=action, entity=entity, entity_id=entity_id,
                 metadata=metadata or {}, request=request)


class WarehouseIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=160)
    location: str | None = None


class SupplierIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=180)
    tax_id: str | None = None
    contact_name: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None


class PurchaseLineIn(BaseModel):
    product_id: int
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unit_cost: Decimal = Field(ge=0, max_digits=14, decimal_places=4)


class PurchaseOrderIn(BaseModel):
    order_number: str = Field(min_length=1, max_length=60)
    supplier_id: int
    warehouse_id: int
    notes: str | None = None
    lines: list[PurchaseLineIn] = Field(min_length=1, max_length=200)


class ReceiveLineIn(BaseModel):
    line_id: int
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    batch_number: str = Field(min_length=1, max_length=100)
    expires_on: date
    manufactured_on: date | None = None


class ReceiveOrderIn(BaseModel):
    lines: list[ReceiveLineIn] = Field(min_length=1, max_length=200)


class TransferLineIn(BaseModel):
    batch_id: int
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)


class TransferIn(BaseModel):
    transfer_number: str = Field(min_length=1, max_length=60)
    source_warehouse_id: int
    destination_warehouse_id: int
    notes: str | None = None
    lines: list[TransferLineIn] = Field(min_length=1, max_length=200)


@router.get("/warehouses", dependencies=[READ])
def list_warehouses(db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    return db.query(PharmacyWarehouse).filter_by(tenant_id=_tenant(user), is_active=1).order_by(PharmacyWarehouse.name).all()


@router.post("/warehouses", status_code=201, dependencies=[WRITE])
def create_warehouse(payload: WarehouseIn, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    obj = PharmacyWarehouse(tenant_id=_tenant(user), code=payload.code.strip(), name=payload.name.strip(), location=payload.location)
    db.add(obj)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Warehouse code already exists in this clinic")
    db.refresh(obj)
    result = {"id": obj.id, "tenant_id": obj.tenant_id, "code": obj.code, "name": obj.name,
              "location": obj.location, "is_active": bool(obj.is_active), "created_at": obj.created_at}
    _audit(db, user, request, "pharmacy.warehouse.create", "pharmacy_warehouse", obj.id)
    return result


@router.get("/suppliers", dependencies=[READ])
def list_suppliers(db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    return db.query(PharmacySupplier).filter_by(tenant_id=_tenant(user), is_active=1).order_by(PharmacySupplier.name).all()


@router.post("/suppliers", status_code=201, dependencies=[WRITE])
def create_supplier(payload: SupplierIn, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    obj = PharmacySupplier(tenant_id=_tenant(user), **payload.model_dump())
    obj.code, obj.name = obj.code.strip(), obj.name.strip()
    db.add(obj)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Supplier code already exists in this clinic")
    db.refresh(obj)
    result = {"id": obj.id, "tenant_id": obj.tenant_id, "code": obj.code, "name": obj.name,
              "tax_id": obj.tax_id, "contact_name": obj.contact_name, "email": obj.email,
              "phone": obj.phone, "address": obj.address, "is_active": bool(obj.is_active),
              "created_at": obj.created_at}
    _audit(db, user, request, "pharmacy.supplier.create", "pharmacy_supplier", obj.id)
    return result


@router.get("/batches", dependencies=[READ])
def list_batches(product_id: int | None = None, warehouse_id: int | None = None,
                 expiry: str | None = Query(default=None, pattern="^(expired|30|60|90|all)$"),
                 db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    q = db.query(PharmacyBatch).filter(PharmacyBatch.tenant_id == _tenant(user))
    if product_id is not None:
        q = q.filter(PharmacyBatch.product_id == product_id)
    if warehouse_id is not None:
        q = q.filter(PharmacyBatch.warehouse_id == warehouse_id)
    today = date.today()
    if expiry == "expired":
        q = q.filter(PharmacyBatch.expires_on < today)
    elif expiry in {"30", "60", "90"}:
        q = q.filter(PharmacyBatch.expires_on >= today, PharmacyBatch.expires_on <= today + timedelta(days=int(expiry)))
    rows = q.order_by(PharmacyBatch.expires_on.asc(), PharmacyBatch.id.asc()).limit(1000).all()
    return [{"id": b.id, "product_id": b.product_id, "warehouse_id": b.warehouse_id,
        "batch_number": b.batch_number, "manufactured_on": b.manufactured_on, "expires_on": b.expires_on,
        "quantity": str(b.quantity), "unit_cost": str(b.unit_cost), "supplier_id": b.supplier_id,
        "expired": b.expires_on < today, "days_to_expiry": (b.expires_on - today).days} for b in rows]


@router.get("/stock-summary", dependencies=[READ])
def stock_summary(db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    rows = db.query(PharmacyBatch.product_id, PharmacyBatch.warehouse_id,
        func.sum(PharmacyBatch.quantity).label("quantity")).filter(
        PharmacyBatch.tenant_id == _tenant(user)).group_by(
        PharmacyBatch.product_id, PharmacyBatch.warehouse_id).all()
    return [{"product_id": r.product_id, "warehouse_id": r.warehouse_id, "quantity": str(r.quantity)} for r in rows]


@router.post("/purchase-orders", status_code=201, dependencies=[WRITE])
def create_purchase_order(payload: PurchaseOrderIn, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    tenant_id = _tenant(user)
    supplier = db.query(PharmacySupplier).filter_by(id=payload.supplier_id, tenant_id=tenant_id, is_active=1).first()
    warehouse = db.query(PharmacyWarehouse).filter_by(id=payload.warehouse_id, tenant_id=tenant_id, is_active=1).first()
    if not supplier or not warehouse:
        raise HTTPException(404, "Supplier or warehouse not found")
    product_ids = {line.product_id for line in payload.lines}
    products = db.query(PharmacyProduct).filter(PharmacyProduct.tenant_id == tenant_id,
        PharmacyProduct.id.in_(product_ids), PharmacyProduct.is_active.is_(True)).all()
    if len(products) != len(product_ids):
        raise HTTPException(404, "One or more products were not found")
    order = PharmacyPurchaseOrder(tenant_id=tenant_id, supplier_id=supplier.id, warehouse_id=warehouse.id,
        order_number=payload.order_number.strip(), notes=payload.notes, created_by=user.id)
    db.add(order)
    db.flush()
    created_lines = []
    for line in payload.lines:
        row = PharmacyPurchaseOrderLine(tenant_id=tenant_id, purchase_order_id=order.id,
            product_id=line.product_id, ordered_quantity=line.quantity, unit_cost=line.unit_cost)
        db.add(row)
        created_lines.append(row)
    db.flush()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Purchase order number already exists")
    db.refresh(order)
    _audit(db, user, request, "pharmacy.purchase_order.create", "pharmacy_purchase_order", order.id)
    return {"id": order.id, "order_number": order.order_number, "status": order.status,
            "supplier_id": order.supplier_id, "warehouse_id": order.warehouse_id,
            "lines": [{"id": row.id, "product_id": row.product_id,
                       "ordered_quantity": str(row.ordered_quantity),
                       "received_quantity": str(row.received_quantity),
                       "unit_cost": str(row.unit_cost)} for row in created_lines]}


@router.get("/purchase-orders", dependencies=[READ])
def list_purchase_orders(db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    tenant_id = _tenant(user)
    orders = db.query(PharmacyPurchaseOrder).filter_by(tenant_id=tenant_id).order_by(
        PharmacyPurchaseOrder.created_at.desc()).limit(200).all()
    result = []
    for order in orders:
        lines = db.query(PharmacyPurchaseOrderLine).filter_by(
            tenant_id=tenant_id, purchase_order_id=order.id).order_by(PharmacyPurchaseOrderLine.id).all()
        result.append({"id": order.id, "order_number": order.order_number, "status": order.status,
            "supplier_id": order.supplier_id, "warehouse_id": order.warehouse_id,
            "created_at": order.created_at, "lines": [{"id": row.id, "product_id": row.product_id,
                "ordered_quantity": str(row.ordered_quantity), "received_quantity": str(row.received_quantity),
                "unit_cost": str(row.unit_cost)} for row in lines]})
    return result


@router.post("/purchase-orders/{order_id}/receive", dependencies=[WRITE])
def receive_purchase_order(order_id: int, payload: ReceiveOrderIn, request: Request,
                           db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    tenant_id = _tenant(user)
    order = db.query(PharmacyPurchaseOrder).filter_by(id=order_id, tenant_id=tenant_id).with_for_update().first()
    if not order or order.status not in {"draft", "ordered", "partially_received"}:
        raise HTTPException(404 if not order else 409, "Purchase order cannot be received")
    lines = {line.id: line for line in db.query(PharmacyPurchaseOrderLine).filter_by(
        purchase_order_id=order.id, tenant_id=tenant_id).with_for_update().all()}
    seen = set()
    for received in payload.lines:
        if received.line_id in seen:
            raise HTTPException(422, "Duplicate purchase order line")
        seen.add(received.line_id)
        line = lines.get(received.line_id)
        if not line:
            raise HTTPException(404, "Purchase order line not found")
        if received.expires_on < date.today():
            raise HTTPException(422, "Cannot receive an expired batch")
        if received.quantity + line.received_quantity > line.ordered_quantity:
            raise HTTPException(422, "Received quantity exceeds the ordered quantity")
        product = db.query(PharmacyProduct).filter_by(id=line.product_id, tenant_id=tenant_id, is_active=True).first()
        if not product:
            raise HTTPException(409, "The product is no longer active")
        batch = db.query(PharmacyBatch).filter_by(tenant_id=tenant_id, warehouse_id=order.warehouse_id,
            product_id=line.product_id, batch_number=received.batch_number.strip()).with_for_update().first()
        if batch:
            if batch.expires_on != received.expires_on:
                raise HTTPException(409, "Batch number already exists with a different expiry")
            batch.quantity += received.quantity
        else:
            batch = PharmacyBatch(tenant_id=tenant_id, product_id=line.product_id, warehouse_id=order.warehouse_id,
                batch_number=received.batch_number.strip(), manufactured_on=received.manufactured_on,
                expires_on=received.expires_on, quantity=received.quantity, unit_cost=line.unit_cost, supplier_id=order.supplier_id)
            db.add(batch)
            db.flush()
        line.received_quantity += received.quantity
        db.add(PharmacyStockMovement(tenant_id=tenant_id, product_id=line.product_id, batch_id=batch.id,
            warehouse_id=order.warehouse_id, quantity_delta=received.quantity, movement_type="purchase_receipt",
            reference_type="purchase_order", reference_id=order.id, user_id=user.id))
    all_received = all(line.received_quantity == line.ordered_quantity for line in lines.values())
    any_received = any(line.received_quantity > 0 for line in lines.values())
    order.status = "received" if all_received else ("partially_received" if any_received else "ordered")
    if all_received:
        order.received_at = datetime.now(timezone.utc)
    db.commit()
    _audit(db, user, request, "pharmacy.purchase_order.receive", "pharmacy_purchase_order", order.id,
           {"received_lines": len(payload.lines)})
    return {"id": order.id, "status": order.status}


@router.post("/transfers", status_code=201, dependencies=[WRITE])
def create_transfer(payload: TransferIn, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    tenant_id = _tenant(user)
    if payload.source_warehouse_id == payload.destination_warehouse_id:
        raise HTTPException(422, "Source and destination warehouses must differ")
    wh_ids = {payload.source_warehouse_id, payload.destination_warehouse_id}
    warehouses = db.query(PharmacyWarehouse).filter(PharmacyWarehouse.tenant_id == tenant_id,
        PharmacyWarehouse.id.in_(wh_ids), PharmacyWarehouse.is_active == 1).all()
    if len(warehouses) != 2:
        raise HTTPException(404, "Warehouse not found")
    transfer = PharmacyTransfer(tenant_id=tenant_id, transfer_number=payload.transfer_number.strip(),
        source_warehouse_id=payload.source_warehouse_id, destination_warehouse_id=payload.destination_warehouse_id,
        notes=payload.notes, created_by=user.id)
    db.add(transfer)
    db.flush()
    for line in payload.lines:
        batch = db.query(PharmacyBatch).filter_by(id=line.batch_id, tenant_id=tenant_id,
            warehouse_id=payload.source_warehouse_id).with_for_update().first()
        if not batch or batch.expires_on < date.today() or batch.quantity < line.quantity:
            db.rollback()
            raise HTTPException(409, "Source batch unavailable, expired, or insufficient")
        batch.quantity -= line.quantity
        db.add(PharmacyStockMovement(tenant_id=tenant_id, product_id=batch.product_id, batch_id=batch.id,
            warehouse_id=payload.source_warehouse_id, quantity_delta=-line.quantity,
            movement_type="transfer_out", reference_type="transfer", reference_id=transfer.id, user_id=user.id))
        dest_batch = db.query(PharmacyBatch).filter_by(tenant_id=tenant_id, warehouse_id=payload.destination_warehouse_id,
            product_id=batch.product_id, batch_number=batch.batch_number).with_for_update().first()
        if dest_batch:
            if dest_batch.expires_on != batch.expires_on:
                db.rollback()
                raise HTTPException(409, "Destination batch expiry conflict")
            dest_batch.quantity += line.quantity
        else:
            dest_batch = PharmacyBatch(tenant_id=tenant_id, product_id=batch.product_id,
                warehouse_id=payload.destination_warehouse_id, batch_number=batch.batch_number,
                manufactured_on=batch.manufactured_on, expires_on=batch.expires_on, quantity=line.quantity,
                unit_cost=batch.unit_cost, supplier_id=batch.supplier_id)
            db.add(dest_batch)
            db.flush()
        db.add(PharmacyStockMovement(tenant_id=tenant_id, product_id=batch.product_id, batch_id=dest_batch.id,
            warehouse_id=payload.destination_warehouse_id, quantity_delta=line.quantity,
            movement_type="transfer_in", reference_type="transfer", reference_id=transfer.id, user_id=user.id))
        db.add(PharmacyTransferLine(tenant_id=tenant_id, transfer_id=transfer.id, batch_id=batch.id, quantity=line.quantity))
    transfer.status = "completed"
    transfer.completed_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Transfer number already exists")
    _audit(db, user, request, "pharmacy.transfer.complete", "pharmacy_transfer", transfer.id)
    return {"id": transfer.id, "status": transfer.status}


@router.get("/expiry-alerts", dependencies=[READ])
def expiry_alerts(days: int = Query(default=90, ge=1, le=365),
                  db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    today = date.today()
    rows = db.query(PharmacyBatch, PharmacyProduct.name).join(PharmacyProduct,
        PharmacyProduct.id == PharmacyBatch.product_id).filter(
        PharmacyBatch.tenant_id == _tenant(user), PharmacyBatch.quantity > 0,
        PharmacyBatch.expires_on <= today + timedelta(days=days)).order_by(PharmacyBatch.expires_on).limit(500).all()
    return [{"batch_id": b.id, "product_id": b.product_id, "product_name": name,
        "warehouse_id": b.warehouse_id, "batch_number": b.batch_number, "expires_on": b.expires_on,
        "quantity": str(b.quantity), "expired": b.expires_on < today,
        "days_to_expiry": (b.expires_on - today).days} for b, name in rows]
