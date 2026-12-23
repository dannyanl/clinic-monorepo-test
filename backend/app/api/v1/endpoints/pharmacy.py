"""Tenant-scoped pharmacy catalogue; inventory and dispensing are separate workflows."""
from typing import Literal
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import false, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.database.database import get_db
from app.models import PharmacyProduct, Tenant, User

router = APIRouter()
READ = Depends(require_permission("pharmacy_catalog", "read", "admin", "pharmacist", "doctor"))
WRITE = Depends(require_permission("pharmacy_catalog", "write", "admin", "pharmacist"))


class ProductIn(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    barcode: str | None = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    generic_name: str | None = None
    active_ingredient: str | None = None
    strength: str | None = None
    dosage_form: str | None = None
    route: str | None = None
    presentation: str | None = None
    unit_of_measure: str = "unit"
    manufacturer: str | None = None
    marketing_authorization_holder: str | None = None
    therapeutic_class: str | None = None
    product_kind: Literal["medication", "medical_device", "medical_supply", "vaccine", "biologic"] = "medication"
    sale_condition: Literal["otc", "prescription", "hospital_use", "controlled", "jurisdiction_restricted"] = "prescription"
    jurisdiction_code: str = Field(default="GLOBAL", min_length=2, max_length=8)
    regulatory_code: str | None = None
    storage_conditions: str | None = None
    requires_prescription: bool = True
    controlled_substance: bool = False
    antibiotic: bool = False
    biologic: bool = False
    medical_device_class: str | None = None


class ProductUpdate(BaseModel):
    barcode: str | None = None
    name: str | None = None
    generic_name: str | None = None
    active_ingredient: str | None = None
    strength: str | None = None
    dosage_form: str | None = None
    route: str | None = None
    presentation: str | None = None
    unit_of_measure: str | None = None
    manufacturer: str | None = None
    marketing_authorization_holder: str | None = None
    therapeutic_class: str | None = None
    product_kind: Literal["medication", "medical_device", "medical_supply", "vaccine", "biologic"] | None = None
    sale_condition: Literal["otc", "prescription", "hospital_use", "controlled", "jurisdiction_restricted"] | None = None
    jurisdiction_code: str | None = None
    regulatory_code: str | None = None
    storage_conditions: str | None = None
    requires_prescription: bool | None = None
    controlled_substance: bool | None = None
    antibiotic: bool | None = None
    biologic: bool | None = None
    medical_device_class: str | None = None


class ProductOut(BaseModel):
    id: int
    sku: str
    barcode: str | None
    name: str
    generic_name: str | None
    active_ingredient: str | None
    strength: str | None
    dosage_form: str | None
    route: str | None
    presentation: str | None
    unit_of_measure: str
    manufacturer: str | None
    marketing_authorization_holder: str | None
    therapeutic_class: str | None
    product_kind: str
    sale_condition: str
    jurisdiction_code: str
    regulatory_code: str | None
    storage_conditions: str | None
    requires_prescription: bool
    controlled_substance: bool
    antibiotic: bool
    biologic: bool
    medical_device_class: str | None
    retail_price: Decimal
    retail_currency: str
    retail_tax_rate: Decimal
    is_active: bool
    model_config = ConfigDict(from_attributes=True)


def _scoped(db: Session, user: User):
    # Authentication resolves the selected clinic onto user.tenant_id and
    # rejects inactive home tenants / unaccepted cross-clinic memberships.
    # Use that effective request context directly for consistent reads/writes.
    if not user or user.tenant_id is None:
        return db.query(PharmacyProduct).filter(false())
    return db.query(PharmacyProduct).filter(PharmacyProduct.tenant_id == user.tenant_id)


@router.get("", response_model=list[ProductOut], dependencies=[READ])
def list_products(q: str | None = Query(default=None, max_length=120), product_kind: str | None = None,
                  sale_condition: str | None = None, include_inactive: bool = False,
                  db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    query = _scoped(db, user)
    if not include_inactive:
        query = query.filter(PharmacyProduct.is_active.is_(True))
    if product_kind in {"medication", "medical_device", "medical_supply", "vaccine", "biologic"}:
        query = query.filter(PharmacyProduct.product_kind == product_kind)
    if sale_condition in {"otc", "prescription", "hospital_use", "controlled", "jurisdiction_restricted"}:
        query = query.filter(PharmacyProduct.sale_condition == sale_condition)
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(PharmacyProduct.sku.ilike(term), PharmacyProduct.barcode.ilike(term),
            PharmacyProduct.name.ilike(term), PharmacyProduct.generic_name.ilike(term),
            PharmacyProduct.active_ingredient.ilike(term)))
    return query.order_by(PharmacyProduct.name.asc()).limit(250).all()


@router.post("", response_model=ProductOut, status_code=201, dependencies=[WRITE])
def create_product(payload: ProductIn, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(get_current_active_user)):
    tenant = db.get(Tenant, user.tenant_id) if user.tenant_id is not None else None
    if not tenant or tenant.status != "active":
        raise HTTPException(403, "An active clinic context is required")
    if payload.controlled_substance and payload.sale_condition != "controlled":
        raise HTTPException(422, "Controlled products must use the controlled sale condition")
    if payload.sale_condition == "otc" and payload.requires_prescription:
        raise HTTPException(422, "OTC products cannot require a prescription")
    data = payload.model_dump()
    data["sku"] = data["sku"].strip()
    data["name"] = data["name"].strip()
    data["barcode"] = data["barcode"].strip() if data["barcode"] else None
    obj = PharmacyProduct(tenant_id=user.tenant_id, **data)
    db.add(obj)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "SKU or barcode already exists in this clinic")
    db.refresh(obj)
    log_activity(db, user_id=user.id, action="pharmacy.catalog.create", entity="pharmacy_product",
                 entity_id=obj.id, metadata={"sku": obj.sku}, request=request)
    return obj


@router.patch("/{product_id}", response_model=ProductOut, dependencies=[WRITE])
def update_product(product_id: int, payload: ProductUpdate, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(get_current_active_user)):
    obj = _scoped(db, user).filter(PharmacyProduct.id == product_id, PharmacyProduct.is_active.is_(True)).first()
    if not obj:
        raise HTTPException(404, "Product not found")
    data = payload.model_dump(exclude_unset=True)
    requires_rx = data.get("requires_prescription", obj.requires_prescription)
    sale_condition = data.get("sale_condition", obj.sale_condition)
    controlled = data.get("controlled_substance", obj.controlled_substance)
    if sale_condition == "otc" and requires_rx:
        raise HTTPException(422, "OTC products cannot require a prescription")
    if controlled and sale_condition != "controlled":
        raise HTTPException(422, "Controlled products must use the controlled sale condition")
    for key, value in data.items():
        setattr(obj, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Barcode already exists in this clinic")
    db.refresh(obj)
    log_activity(db, user_id=user.id, action="pharmacy.catalog.update", entity="pharmacy_product",
                 entity_id=obj.id, request=request)
    return obj


@router.delete("/{product_id}", status_code=204, dependencies=[WRITE])
def archive_product(product_id: int, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(get_current_active_user)):
    obj = _scoped(db, user).filter(PharmacyProduct.id == product_id, PharmacyProduct.is_active.is_(True)).first()
    if not obj:
        raise HTTPException(404, "Product not found")
    obj.is_active = False
    db.commit()
    log_activity(db, user_id=user.id, action="pharmacy.catalog.archive", entity="pharmacy_product",
                 entity_id=obj.id, request=request)
