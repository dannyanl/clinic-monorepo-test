"""Inventory management — medications (OTC/Rx) and supplies with full audit trail."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.core.tenant_guard import tenant_scope_ids
from app.database.database import get_db
from app.models import Doctor, InventoryItem, InventoryMovement, MedicalRecord, Patient, Prescription, User
from app.services.saas_billing_service import assert_plan_feature


def _require_inventory_plan(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    if me.tenant_id is not None:
        assert_plan_feature(db, me.tenant_id, "inventory")


router = APIRouter(dependencies=[
    Depends(_require_inventory_plan),
    Depends(require_permission("inventory", "read", "admin", "receptionist", "doctor", "pharmacist")),
])

def _lock_inventory_stock(db: Session, item_id: int) -> None:
    """Serialize stock checks and updates for one item within this transaction."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext('clinix:inventory-stock'), :item_id)"),
            {"item_id": int(item_id)},
        )


MEDICATION_TYPES = {"otc", "prescription", "supply"}
MOVEMENT_TYPES = {"manual", "prescription_dispensed", "purchase", "adjustment", "expiry", "return"}


class ItemIn(BaseModel):
    sku: str
    name: str
    unit: str = "unit"
    location_id: Optional[int] = None
    stock: int = Field(default=0, ge=0)
    min_stock: int = Field(default=0, ge=0)
    cost: float = Field(default=0, ge=0)
    medication_type: str = "supply"   # 'otc' | 'prescription' | 'supply'


class ItemUpdate(BaseModel):
    name: Optional[str] = None
    unit: Optional[str] = None
    location_id: Optional[int] = None
    min_stock: Optional[int] = Field(default=None, ge=0)
    cost: Optional[float] = Field(default=None, ge=0)
    medication_type: Optional[str] = None


class MovementIn(BaseModel):
    delta: int
    reason: Optional[str] = None
    movement_type: str = "manual"
    prescription_id: Optional[int] = None   # link to a doctor's prescription


class ItemOut(BaseModel):
    id: int
    sku: str
    name: str
    unit: str
    location_id: Optional[int]
    stock: int
    min_stock: int
    cost: float
    medication_type: str
    low: bool

    model_config = ConfigDict(from_attributes=True)


class MovementOut(BaseModel):
    id: int
    item_id: int
    delta: int
    reason: Optional[str]
    movement_type: str
    prescription_id: Optional[int]
    user_id: Optional[int]
    created_at: str

    model_config = ConfigDict(from_attributes=True)


@router.get("")
def list_items(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
    low_only: bool = False,
    medication_type: Optional[str] = Query(None),
):
    q = db.query(InventoryItem)
    # Empty scope must never fall back to a global inventory listing.
    q = q.filter(
        InventoryItem.tenant_id.in_(tenant_scope_ids(user, db)),
        InventoryItem.is_active.is_(True),
    )
    if medication_type and medication_type in MEDICATION_TYPES:
        q = q.filter(InventoryItem.medication_type == medication_type)
    rows = q.order_by(InventoryItem.name).all()
    if low_only:
        rows = [r for r in rows if r.stock <= r.min_stock]
    return [
        {
            "id": r.id, "sku": r.sku, "name": r.name, "unit": r.unit,
            "location_id": r.location_id, "stock": r.stock, "min_stock": r.min_stock,
            "cost": float(r.cost), "medication_type": r.medication_type,
            "low": r.stock <= r.min_stock,
        }
        for r in rows
    ]


@router.post("", status_code=201,
             dependencies=[Depends(require_permission("inventory", "write", "admin", "doctor", "pharmacist", "receptionist"))])
def create_item(payload: ItemIn, request: Request,
                db: Session = Depends(get_db),
                user: User = Depends(get_current_active_user)):
    if payload.medication_type not in MEDICATION_TYPES:
        raise HTTPException(400, f"medication_type must be one of: {MEDICATION_TYPES}")
    existing = db.query(InventoryItem).filter(
        InventoryItem.sku == payload.sku,
        InventoryItem.tenant_id.in_(tenant_scope_ids(user, db)),
    ).first()
    if existing:
        raise HTTPException(409, "SKU already exists for this clinic")
    obj = InventoryItem(**payload.model_dump(), tenant_id=user.tenant_id)
    db.add(obj)
    db.flush()
    if obj.stock > 0:
        db.add(InventoryMovement(
            item_id=obj.id,
            tenant_id=obj.tenant_id,
            delta=obj.stock,
            reason="Initial stock",
            movement_type="adjustment",
            user_id=user.id,
        ))
    db.commit()
    db.refresh(obj)
    log_activity(db, user_id=user.id, action="inventory.create",
                 entity="inventory_item", entity_id=obj.id,
                 metadata={"sku": obj.sku, "name": obj.name}, request=request)
    return {"id": obj.id}


@router.patch("/{item_id}",
            dependencies=[Depends(require_permission("inventory", "write", "admin", "doctor", "pharmacist"))])
def update_item(item_id: int, payload: ItemUpdate, request: Request,
                db: Session = Depends(get_db),
                user: User = Depends(get_current_active_user)):
    item = db.query(InventoryItem).filter(
        InventoryItem.id == item_id,
        InventoryItem.tenant_id.in_(tenant_scope_ids(user, db)),
        InventoryItem.is_active.is_(True),
    ).first()
    if not item:
        raise HTTPException(404, "Item not found")
    if payload.medication_type is not None and payload.medication_type not in MEDICATION_TYPES:
        raise HTTPException(400, f"medication_type must be one of: {MEDICATION_TYPES}")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(item, k, v)
    db.commit()
    log_activity(db, user_id=user.id, action="inventory.update",
                 entity="inventory_item", entity_id=item_id, request=request)
    return {"id": item.id}


@router.post("/{item_id}/movement",
            dependencies=[Depends(require_permission("inventory", "write", "admin", "doctor", "pharmacist"))])
def movement(item_id: int, payload: MovementIn, request: Request,
             db: Session = Depends(get_db),
             user: User = Depends(get_current_active_user)):
    scopes = tenant_scope_ids(user, db)
    _lock_inventory_stock(db, item_id)
    item = db.query(InventoryItem).filter(
        InventoryItem.id == item_id,
        InventoryItem.tenant_id.in_(scopes),
        InventoryItem.is_active.is_(True),
    ).first()
    if not item:
        raise HTTPException(404, "Item not found")
    if payload.movement_type not in MOVEMENT_TYPES:
        raise HTTPException(400, f"movement_type must be one of: {MOVEMENT_TYPES}")
    if payload.delta == 0:
        raise HTTPException(400, "Movement delta cannot be zero")

    # A prescription dispensing must reference a prescription from this clinic.
    if payload.movement_type == "prescription_dispensed":
        if payload.prescription_id is None:
            raise HTTPException(400, "A prescription is required for dispensing")
        if payload.delta >= 0:
            raise HTTPException(400, "Dispensing movements must reduce stock")
        if item.medication_type != "prescription":
            raise HTTPException(400, "Only prescription inventory items can be dispensed against a prescription")
        rx = db.query(Prescription).join(
            MedicalRecord, Prescription.record_id == MedicalRecord.id,
        ).join(
            Patient, MedicalRecord.patient_id == Patient.id,
        ).join(
            Doctor, MedicalRecord.doctor_id == Doctor.id,
        ).filter(
            Prescription.id == payload.prescription_id,
            Patient.tenant_id.in_(scopes),
            Doctor.tenant_id.in_(scopes),
        ).first()
        if not rx:
            raise HTTPException(404, "Prescription not found in this clinic")
    elif payload.prescription_id is not None:
        raise HTTPException(400, "Prescription IDs are only valid for prescription dispensing")

    if payload.movement_type in {"purchase", "return"} and payload.delta <= 0:
        raise HTTPException(400, "Purchase and return movements must increase stock")
    if payload.movement_type == "expiry" and payload.delta >= 0:
        raise HTTPException(400, "Expiry movements must reduce stock")

    # Prevent negative stock
    new_stock = item.stock + payload.delta
    if new_stock < 0:
        raise HTTPException(400, f"Insufficient stock. Current: {item.stock}")

    item.stock = new_stock
    mv = InventoryMovement(
        item_id=item.id,
        tenant_id=item.tenant_id,
        delta=payload.delta,
        reason=payload.reason,
        movement_type=payload.movement_type,
        prescription_id=payload.prescription_id,
        user_id=user.id,
    )
    db.add(mv)
    db.commit()
    log_activity(db, user_id=user.id, action="inventory.movement",
                 entity="inventory_item", entity_id=item_id,
                 metadata={
                     "delta": payload.delta, "new_stock": new_stock,
                     "movement_type": payload.movement_type,
                     "prescription_id": payload.prescription_id,
                 }, request=request)
    return {"stock": item.stock}


@router.get("/{item_id}/movements", response_model=list[MovementOut])
def list_movements(item_id: int, db: Session = Depends(get_db),
                   user: User = Depends(get_current_active_user)):
    item = db.query(InventoryItem).filter(
        InventoryItem.id == item_id, InventoryItem.tenant_id.in_(tenant_scope_ids(user, db))
    ).first()
    if not item:
        raise HTTPException(404, "Item not found")
    mvs = (
        db.query(InventoryMovement)
        .filter(
            InventoryMovement.item_id == item_id,
            InventoryMovement.tenant_id.in_(tenant_scope_ids(user, db)),
        )
        .order_by(InventoryMovement.created_at.desc())
        .all()
    )
    return [
        MovementOut(
            id=m.id, item_id=m.item_id, delta=m.delta, reason=m.reason,
            movement_type=m.movement_type, prescription_id=m.prescription_id,
            user_id=m.user_id, created_at=m.created_at.isoformat(),
        )
        for m in mvs
    ]


@router.delete("/{item_id}", status_code=204,
               dependencies=[Depends(require_permission("inventory", "delete", "admin"))])
def delete_item(item_id: int, request: Request,
                db: Session = Depends(get_db),
                user: User = Depends(get_current_active_user)):
    item = db.query(InventoryItem).filter(
        InventoryItem.id == item_id,
        InventoryItem.tenant_id.in_(tenant_scope_ids(user, db)),
        InventoryItem.is_active.is_(True),
    ).first()
    if not item:
        raise HTTPException(404, "Item not found")
    item.is_active = False
    db.commit()
    log_activity(db, user_id=user.id, action="inventory.archive",
                 entity="inventory_item", entity_id=item_id, request=request)
