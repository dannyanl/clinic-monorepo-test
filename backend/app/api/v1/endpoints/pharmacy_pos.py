"""Tenant-isolated pharmacy POS, manual tender capture and returns."""
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.core.phi_audit import log_phi, log_phi_batch
from app.database.database import get_db
from app.models import (
    PharmacyProduct, PharmacyWarehouse, PharmacyBatch, PharmacyStockMovement,
    PharmacyCashSession, PharmacySale, PharmacySaleLine, PharmacySalePayment,
    PharmacySaleReturn, PharmacySaleReturnLine, Tenant, User,
)

router = APIRouter()
READ = Depends(require_permission("pharmacy_pos", "read", "admin", "pharmacist"))
WRITE = Depends(require_permission("pharmacy_pos", "write", "admin", "pharmacist"))
CENT = Decimal("0.01")


def _tenant(user: User) -> int:
    if user.tenant_id is None:
        raise HTTPException(403, "An active clinic context is required")
    return user.tenant_id


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _return_line_refund_amount(line_total: Decimal, quantity: Decimal, already_returned: Decimal, returning: Decimal) -> Decimal:
    """Allocate cents cumulatively so successive partial returns equal line_total."""
    cumulative = _money(line_total * (already_returned + returning) / quantity)
    previous = _money(line_total * already_returned / quantity)
    return _money(cumulative - previous)


def _session_out(row: PharmacyCashSession, db: Session) -> dict:
    payments = db.query(func.coalesce(func.sum(PharmacySalePayment.amount), 0)).filter(
        PharmacySalePayment.tenant_id == row.tenant_id,
        PharmacySalePayment.cash_session_id == row.id,
        PharmacySalePayment.method == "cash",
    ).scalar() or Decimal("0")
    refunds = db.query(func.coalesce(func.sum(PharmacySaleReturn.refund_total), 0)).filter(
        PharmacySaleReturn.tenant_id == row.tenant_id,
        PharmacySaleReturn.refund_method == "cash",
        PharmacySaleReturn.cash_session_id == row.id,
    ).scalar() or Decimal("0")
    expected = _money(Decimal(str(row.opening_amount)) + Decimal(str(payments)) - Decimal(str(refunds)))
    return {"id":row.id,"session_number":row.session_number,"warehouse_id":row.warehouse_id,
        "currency":row.currency,"status":row.status,"opening_amount":str(row.opening_amount),
        "closing_amount":str(row.closing_amount),"cash_received":str(_money(Decimal(str(payments)))),
        "cash_refunded":str(_money(Decimal(str(refunds)))),"expected_cash":str(expected),
        "opened_at":row.opened_at,"closed_at":row.closed_at,"opened_by_id":row.opened_by_id,
        "closed_by_id":row.closed_by_id,"closing_notes":row.closing_notes}


class JurisdictionIn(BaseModel):
    jurisdiction_code: str = Field(min_length=2,max_length=8)


class CashOpenIn(BaseModel):
    session_number: str = Field(min_length=1,max_length=64)
    warehouse_id: int
    currency: str = Field(min_length=3,max_length=3)
    opening_amount: Decimal = Field(ge=0,max_digits=14,decimal_places=2)


class CashCloseIn(BaseModel):
    closing_amount: Decimal = Field(ge=0,max_digits=14,decimal_places=2)
    closing_notes: str | None = Field(default=None,max_length=2000)


class PriceIn(BaseModel):
    retail_price: Decimal = Field(ge=0,max_digits=14,decimal_places=4)
    retail_currency: str = Field(min_length=3,max_length=3)
    retail_tax_rate: Decimal = Field(ge=0,le=100,max_digits=5,decimal_places=2)


class SaleLineIn(BaseModel):
    product_id: int
    quantity: Decimal = Field(gt=0,max_digits=14,decimal_places=3)


class TenderIn(BaseModel):
    amount: Decimal = Field(gt=0,max_digits=14,decimal_places=2)
    method: str
    reference: str | None = Field(default=None,max_length=160)


class SaleIn(BaseModel):
    cash_session_id: int
    patient_id: int | None = None
    customer_name: str | None = Field(default=None,max_length=180)
    customer_reference: str | None = Field(default=None,max_length=100)
    notes: str | None = Field(default=None,max_length=2000)
    client_request_id: str = Field(min_length=8,max_length=80)
    lines: list[SaleLineIn] = Field(min_length=1,max_length=100)
    payments: list[TenderIn] = Field(min_length=1,max_length=10)


class ReturnLineIn(BaseModel):
    sale_line_id: int
    quantity: Decimal = Field(gt=0,max_digits=14,decimal_places=3)


class ReturnIn(BaseModel):
    client_request_id: str = Field(min_length=8,max_length=80)
    reason: str = Field(min_length=3,max_length=2000)
    refund_method: str
    lines: list[ReturnLineIn] = Field(min_length=1,max_length=100)


def _sale_out(sale: PharmacySale, db: Session) -> dict:
    lines = db.query(PharmacySaleLine).filter_by(tenant_id=sale.tenant_id,sale_id=sale.id).order_by(PharmacySaleLine.id).all()
    tenders = db.query(PharmacySalePayment).filter_by(tenant_id=sale.tenant_id,sale_id=sale.id).order_by(PharmacySalePayment.id).all()
    returns = db.query(PharmacySaleReturn).filter_by(tenant_id=sale.tenant_id,sale_id=sale.id).order_by(PharmacySaleReturn.id).all()
    return {"id":sale.id,"sale_number":sale.sale_number,"invoice_number":sale.sale_number,"document_type":"internal_pharmacy_receipt","status":sale.status,"currency":sale.currency,
        "patient_id":sale.patient_id,"customer_name":sale.customer_name,"subtotal":str(sale.subtotal),
        "tax_total":str(sale.tax_total),"discount_total":str(sale.discount_total),"total":str(sale.total),
        "amount_paid":str(sale.amount_paid),"created_at":sale.created_at,
        "lines":[{"id":x.id,"product_id":x.product_id,"product_name":x.product_name,"sku":x.sku,
          "batch_id":x.batch_id,"quantity":str(x.quantity),"returned_quantity":str(x.returned_quantity),
          "unit_price":str(x.unit_price),"unit_cost":str(x.unit_cost),"line_cost":str(x.line_cost),"gross_profit":str(_money(x.line_subtotal-x.line_cost)),"tax_rate":str(x.tax_rate),"line_total":str(x.line_total)} for x in lines],
        "payments":[{"id":p.id,"amount":str(p.amount),"method":p.method,"reference":p.reference} for p in tenders],
        "returns":[{"id":r.id,"return_number":r.return_number,"refund_total":str(r.refund_total),
          "refund_method":r.refund_method,"cash_session_id":r.cash_session_id,"reason":r.reason,"created_at":r.created_at} for r in returns]}


def _sale_matches_request(sale: PharmacySale, payload: SaleIn, db: Session) -> bool:
    if (sale.cash_session_id != payload.cash_session_id or sale.patient_id != payload.patient_id
        or sale.customer_name != payload.customer_name or sale.customer_reference != payload.customer_reference
        or sale.notes != payload.notes):
        return False
    stored_lines = db.query(PharmacySaleLine).filter_by(tenant_id=sale.tenant_id, sale_id=sale.id).all()
    stored_qty = {}
    for line in stored_lines:
        stored_qty[line.product_id] = stored_qty.get(line.product_id, Decimal("0")) + Decimal(str(line.quantity))
    requested_qty = {line.product_id: line.quantity for line in payload.lines}
    if stored_qty != requested_qty:
        return False
    stored_payments = db.query(PharmacySalePayment).filter_by(tenant_id=sale.tenant_id, sale_id=sale.id).order_by(PharmacySalePayment.id).all()
    requested_payments = [(x.amount, x.method, x.reference) for x in payload.payments]
    actual_payments = [(Decimal(str(x.amount)), x.method, x.reference) for x in stored_payments]
    return actual_payments == requested_payments


def _return_matches_request(ret: PharmacySaleReturn, payload: ReturnIn, db: Session) -> bool:
    if ret.reason != payload.reason.strip() or ret.refund_method != payload.refund_method:
        return False
    stored = db.query(PharmacySaleReturnLine).filter_by(tenant_id=ret.tenant_id, return_id=ret.id).all()
    actual = {(x.sale_line_id, Decimal(str(x.quantity))) for x in stored}
    requested = {(x.sale_line_id, x.quantity) for x in payload.lines}
    return actual == requested and len(actual) == len(payload.lines)


@router.get("/jurisdiction",dependencies=[READ])
def get_jurisdiction(db:Session=Depends(get_db),user:User=Depends(get_current_active_user)):
    tenant=db.get(Tenant,_tenant(user))
    return {"jurisdiction_code":tenant.pharmacy_jurisdiction_code if tenant else None}


@router.put("/jurisdiction",dependencies=[Depends(require_permission("admin","write","admin"))])
def set_jurisdiction(payload:JurisdictionIn,request:Request,db:Session=Depends(get_db),user:User=Depends(get_current_active_user)):
    code=payload.jurisdiction_code.strip().upper()
    if not code.isascii() or not code.isalnum():
        raise HTTPException(422,"Jurisdiction code must be an alphanumeric ISO-style code")
    tenant=db.query(Tenant).filter_by(id=_tenant(user),status="active").with_for_update().first()
    if not tenant:raise HTTPException(403,"An active clinic context is required")
    tenant.pharmacy_jurisdiction_code=code
    db.commit()
    log_activity(db,user_id=user.id,action="pharmacy.pos.jurisdiction.update",entity="tenant",entity_id=tenant.id,
        metadata={"jurisdiction_code":code},request=request)
    return {"jurisdiction_code":code}


@router.get("/cash-sessions",dependencies=[READ])
def list_cash_sessions(status: str | None = Query(default=None,pattern="^(open|closed)$"),
    db:Session=Depends(get_db),user:User=Depends(get_current_active_user)):
    q=db.query(PharmacyCashSession).filter_by(tenant_id=_tenant(user))
    if status:q=q.filter_by(status=status)
    return [_session_out(x,db) for x in q.order_by(PharmacyCashSession.opened_at.desc()).limit(200).all()]


@router.post("/cash-sessions",status_code=201,dependencies=[WRITE])
def open_cash_session(payload:CashOpenIn,request:Request,db:Session=Depends(get_db),user:User=Depends(get_current_active_user)):
    tenant_id=_tenant(user); currency=payload.currency.upper()
    if not currency.isascii() or not currency.isalpha():raise HTTPException(422,"Invalid currency")
    warehouse=db.query(PharmacyWarehouse).filter_by(id=payload.warehouse_id,tenant_id=tenant_id,is_active=1).with_for_update().first()
    if not warehouse:raise HTTPException(404,"Warehouse not found")
    existing=db.query(PharmacyCashSession).filter_by(tenant_id=tenant_id,warehouse_id=warehouse.id,currency=currency,status="open").first()
    if existing:raise HTTPException(409,"An open cash session already exists for this warehouse and currency")
    row=PharmacyCashSession(tenant_id=tenant_id,warehouse_id=warehouse.id,session_number=payload.session_number.strip(),
        currency=currency,opening_amount=payload.opening_amount,opened_by_id=user.id,status="open")
    db.add(row)
    try:db.commit()
    except IntegrityError:db.rollback();raise HTTPException(409,"Session number already exists")
    db.refresh(row);log_activity(db,user_id=user.id,action="pharmacy.pos.cash_session.open",entity="pharmacy_cash_session",entity_id=row.id,request=request)
    return _session_out(row,db)


@router.post("/cash-sessions/{session_id}/close",dependencies=[WRITE])
def close_cash_session(session_id:int,payload:CashCloseIn,request:Request,db:Session=Depends(get_db),user:User=Depends(get_current_active_user)):
    row=db.query(PharmacyCashSession).filter_by(id=session_id,tenant_id=_tenant(user)).with_for_update().first()
    if not row:raise HTTPException(404,"Cash session not found")
    if row.status!="open":raise HTTPException(409,"Cash session is already closed")
    summary=_session_out(row,db);expected=Decimal(summary["expected_cash"])
    row.status="closed";row.closing_amount=payload.closing_amount;row.closed_by_id=user.id
    row.closed_at=datetime.now(timezone.utc);row.closing_notes=payload.closing_notes
    db.commit();db.refresh(row)
    log_activity(db,user_id=user.id,action="pharmacy.pos.cash_session.close",entity="pharmacy_cash_session",entity_id=row.id,
        metadata={"expected_cash":str(expected),"counted_cash":str(payload.closing_amount),"difference":str(payload.closing_amount-expected)},request=request)
    return {**_session_out(row,db),"cash_difference":str(_money(payload.closing_amount-expected))}


@router.post("/prices/{product_id}",dependencies=[WRITE])
def set_retail_price(product_id:int,payload:PriceIn,request:Request,db:Session=Depends(get_db),user:User=Depends(get_current_active_user)):
    product=db.query(PharmacyProduct).filter_by(id=product_id,tenant_id=_tenant(user),is_active=True).with_for_update().first()
    if not product:raise HTTPException(404,"Product not found")
    currency=payload.retail_currency.upper()
    if not currency.isascii() or not currency.isalpha():raise HTTPException(422,"Invalid currency")
    product.retail_price=payload.retail_price;product.retail_currency=currency;product.retail_tax_rate=payload.retail_tax_rate
    db.commit();db.refresh(product)
    log_activity(db,user_id=user.id,action="pharmacy.pos.price.update",entity="pharmacy_product",entity_id=product.id,request=request)
    return {"product_id":product.id,"retail_price":str(product.retail_price),"retail_currency":product.retail_currency,"retail_tax_rate":str(product.retail_tax_rate)}


@router.get("/sales",dependencies=[READ])
def list_sales(request:Request,limit:int=Query(default=100,ge=1,le=300),db:Session=Depends(get_db),user:User=Depends(get_current_active_user)):
    rows=db.query(PharmacySale).filter_by(tenant_id=_tenant(user)).order_by(PharmacySale.created_at.desc()).limit(limit).all()
    accesses=[{"patient_id":x.patient_id,"tenant_id":x.tenant_id,"resource_id":x.id} for x in rows if x.patient_id is not None]
    log_phi_batch(db,user_id=user.id,action="read",resource="pharmacy_sale",request=request,accesses=accesses)
    return [_sale_out(x,db) for x in rows]


@router.post("/sales",status_code=201,dependencies=[WRITE])
def create_sale(payload:SaleIn,request:Request,db:Session=Depends(get_db),user:User=Depends(get_current_active_user)):
    tenant_id=_tenant(user)
    prior=db.query(PharmacySale).filter_by(tenant_id=tenant_id,client_request_id=payload.client_request_id).first()
    if prior:
        if not _sale_matches_request(prior,payload,db):raise HTTPException(409,"Idempotency key was already used with a different sale payload")
        if prior.patient_id:log_phi(db,user_id=user.id,patient_id=prior.patient_id,action="view",resource="pharmacy_sale",resource_id=prior.id,tenant_id=tenant_id,request=request)
        return _sale_out(prior,db)
    session=db.query(PharmacyCashSession).filter_by(id=payload.cash_session_id,tenant_id=tenant_id).with_for_update().first()
    if not session or session.status!="open":raise HTTPException(409,"An open cash session is required")
    if payload.patient_id is not None:
        from app.models import Patient
        patient=db.query(Patient).filter_by(id=payload.patient_id,tenant_id=tenant_id,deleted_at=None).first()
        if not patient:raise HTTPException(404,"Patient not found in this clinic")
    if len({x.product_id for x in payload.lines})!=len(payload.lines):raise HTTPException(422,"Duplicate product lines are not allowed")
    products={x.id:x for x in db.query(PharmacyProduct).filter(PharmacyProduct.tenant_id==tenant_id,
        PharmacyProduct.id.in_([x.product_id for x in payload.lines]),PharmacyProduct.is_active.is_(True)).all()}
    if len(products)!=len(payload.lines):raise HTTPException(404,"One or more products are unavailable")
    tenant=db.get(Tenant,tenant_id)
    jurisdiction=(tenant.pharmacy_jurisdiction_code or "").upper() if tenant else ""
    if not jurisdiction:
        raise HTTPException(409,"Clinic pharmacy jurisdiction must be configured by an administrator before OTC sales")
    if any((p.jurisdiction_code or "").upper()!=jurisdiction for p in products.values()):
        raise HTTPException(409,"Product jurisdiction does not match the clinic pharmacy jurisdiction")
    if any(p.sale_condition!="otc" or p.requires_prescription or p.controlled_substance for p in products.values()):
        raise HTTPException(409,"POS checkout is restricted to products explicitly classified as OTC and not prescription-controlled")
    if any(Decimal(str(p.retail_price)) <= 0 for p in products.values()):
        raise HTTPException(409,"Every OTC product must have a positive retail price before checkout")
    currencies={p.retail_currency for p in products.values()}
    if len(currencies)!=1 or session.currency not in currencies:raise HTTPException(409,"Product prices and cash session must use the same currency")
    subtotal=Decimal("0");tax_total=Decimal("0");prepared=[]
    for item in payload.lines:
        product=products[item.product_id]
        batches=db.query(PharmacyBatch).filter(PharmacyBatch.tenant_id==tenant_id,PharmacyBatch.product_id==product.id,
            PharmacyBatch.warehouse_id==session.warehouse_id,PharmacyBatch.quantity>0,PharmacyBatch.expires_on>=date.today()
        ).order_by(PharmacyBatch.expires_on.asc(),PharmacyBatch.id.asc()).with_for_update().all()
        remaining=item.quantity;allocations=[]
        for batch in batches:
            take=min(remaining,Decimal(str(batch.quantity)))
            if take>0:allocations.append((batch,take));remaining-=take
            if remaining<=0:break
        if remaining>0:raise HTTPException(409,f"Insufficient non-expired stock for SKU {product.sku}")
        line_sub=_money(item.quantity*Decimal(str(product.retail_price)))
        line_tax=_money(line_sub*Decimal(str(product.retail_tax_rate))/Decimal("100"))
        subtotal+=line_sub;tax_total+=line_tax;prepared.append((product,item.quantity,line_sub,line_tax,allocations))
    total=_money(subtotal+tax_total)
    tender_sum=sum((x.amount for x in payload.payments),Decimal("0"))
    if any(x.method not in {"cash","card","bank_transfer","online","other"} for x in payload.payments):
        raise HTTPException(422,"Unsupported payment method")
    if _money(tender_sum)!=total:raise HTTPException(422,"Tender amounts must exactly match the sale total")
    sale=PharmacySale(tenant_id=tenant_id,warehouse_id=session.warehouse_id,cash_session_id=session.id,
        patient_id=payload.patient_id,sale_number="POS-"+uuid4().hex[:12].upper(),currency=session.currency,
        subtotal=_money(subtotal),tax_total=_money(tax_total),discount_total=Decimal("0"),total=total,amount_paid=total,
        customer_name=payload.customer_name,customer_reference=payload.customer_reference,notes=payload.notes,
        client_request_id=payload.client_request_id,cashier_id=user.id,status="paid")
    db.add(sale);db.flush()
    for product,quantity,line_sub,line_tax,allocations in prepared:
        remaining_sub,remaining_tax=line_sub,line_tax
        for allocation_index,(batch,take) in enumerate(allocations):
            is_last=allocation_index==len(allocations)-1
            sub_part=remaining_sub if is_last else _money(line_sub*take/quantity)
            tax_part=remaining_tax if is_last else _money(line_tax*take/quantity)
            remaining_sub-=sub_part;remaining_tax-=tax_part
            batch.quantity-=take
            db.add(PharmacyStockMovement(tenant_id=tenant_id,product_id=product.id,batch_id=batch.id,
                warehouse_id=session.warehouse_id,quantity_delta=-take,movement_type="pos_sale",
                reference_type="pharmacy_sale",reference_id=sale.id,user_id=user.id))
            db.add(PharmacySaleLine(tenant_id=tenant_id,sale_id=sale.id,product_id=product.id,batch_id=batch.id,
                product_name=product.name,sku=product.sku,quantity=take,unit_price=product.retail_price,unit_cost=batch.unit_cost,
                tax_rate=product.retail_tax_rate,line_subtotal=sub_part,line_cost=_money(take*Decimal(str(batch.unit_cost))),
                line_tax=tax_part,line_total=_money(sub_part+tax_part)))
    for tender_index, tender in enumerate(payload.payments):
        db.add(PharmacySalePayment(tenant_id=tenant_id,sale_id=sale.id,cash_session_id=session.id,
            amount=tender.amount,currency=session.currency,method=tender.method,reference=tender.reference,
            idempotency_key=f"{payload.client_request_id}:{tender_index}",
            received_by_id=user.id))
    try:db.commit()
    except IntegrityError:
        db.rollback()
        prior=db.query(PharmacySale).filter_by(tenant_id=tenant_id,client_request_id=payload.client_request_id).first()
        if prior:
            if not _sale_matches_request(prior,payload,db):raise HTTPException(409,"Idempotency key was already used with a different sale payload")
            if prior.patient_id:log_phi(db,user_id=user.id,patient_id=prior.patient_id,action="view",resource="pharmacy_sale",resource_id=prior.id,tenant_id=tenant_id,request=request)
            return _sale_out(prior,db)
        raise HTTPException(409,"Sale request conflicted; verify the result before retrying")
    db.refresh(sale)
    if sale.patient_id:log_phi(db,user_id=user.id,patient_id=sale.patient_id,action="create",resource="pharmacy_sale",resource_id=sale.id,tenant_id=tenant_id,request=request)
    log_activity(db,user_id=user.id,action="pharmacy.pos.sale.create",entity="pharmacy_sale",entity_id=sale.id,
        metadata={"sale_number":sale.sale_number,"total":str(sale.total),"currency":sale.currency},request=request)
    return _sale_out(sale,db)


@router.post("/sales/{sale_id}/returns",status_code=201,dependencies=[WRITE])
def return_sale(sale_id:int,payload:ReturnIn,request:Request,db:Session=Depends(get_db),user:User=Depends(get_current_active_user)):
    tenant_id=_tenant(user)
    if payload.refund_method not in {"cash","card","bank_transfer","online","other"}:raise HTTPException(422,"Unsupported refund method")
    prior=db.query(PharmacySaleReturn).filter_by(tenant_id=_tenant(user),client_request_id=payload.client_request_id).first()
    if prior:
        if prior.sale_id != sale_id or not _return_matches_request(prior, payload, db):
            raise HTTPException(409,"Idempotency key was already used with a different return payload")
        prior_sale=db.query(PharmacySale).filter_by(id=prior.sale_id,tenant_id=tenant_id).first()
        if prior_sale and prior_sale.patient_id:
            log_phi(db,user_id=user.id,patient_id=prior_sale.patient_id,action="view",resource="pharmacy_sale_return",resource_id=prior.id,tenant_id=tenant_id,request=request)
        return {"id":prior.id,"return_number":prior.return_number,"sale_id":prior.sale_id,"refund_total":str(prior.refund_total),"refund_method":prior.refund_method,"cash_session_id":prior.cash_session_id,"restocked":False,"reason":prior.reason,"created_at":prior.created_at}
    sale=db.query(PharmacySale).filter_by(id=sale_id,tenant_id=tenant_id).with_for_update().first()
    if not sale or sale.status in {"void","refunded"}:raise HTTPException(404 if not sale else 409,"Sale is unavailable for returns")
    refund_session=None
    if payload.refund_method=="cash":
        refund_session=db.query(PharmacyCashSession).filter_by(
            tenant_id=tenant_id,warehouse_id=sale.warehouse_id,currency=sale.currency,status="open"
        ).with_for_update().first()
        if not refund_session:
            raise HTTPException(409,"An open cash session in the sale warehouse and currency is required for cash refunds")
    seen=set();total_refund=Decimal("0");prepared=[]
    for entry in payload.lines:
        if entry.sale_line_id in seen:raise HTTPException(422,"Duplicate return line")
        seen.add(entry.sale_line_id)
        line=db.query(PharmacySaleLine).filter_by(id=entry.sale_line_id,tenant_id=tenant_id,sale_id=sale.id).with_for_update().first()
        if not line:raise HTTPException(404,"Sale line not found")
        available=Decimal(str(line.quantity))-Decimal(str(line.returned_quantity))
        if entry.quantity>available:raise HTTPException(409,"Return quantity exceeds the unreturned quantity")
        already_returned=Decimal(str(line.returned_quantity))
        new_returned=already_returned+entry.quantity
        # Difference-of-cumulative rounding guarantees that repeated partial
        # returns sum exactly to the original line total.
        amount=_return_line_refund_amount(
            Decimal(str(line.line_total)), Decimal(str(line.quantity)), already_returned, entry.quantity
        )
        total_refund+=amount;prepared.append((line,entry.quantity,amount))
    total_refund=_money(total_refund)
    if total_refund<=0:raise HTTPException(422,"Refund amount must be positive")
    if refund_session is not None:
        available_cash=Decimal(_session_out(refund_session,db)["expected_cash"])
        if total_refund>available_cash:
            raise HTTPException(409,"Cash session does not have enough available cash for this refund")
    prior_refunds=db.query(func.coalesce(func.sum(PharmacySaleReturn.refund_total),0)).filter_by(tenant_id=tenant_id,sale_id=sale.id).scalar() or Decimal("0")
    if Decimal(str(prior_refunds))+total_refund>Decimal(str(sale.total)):raise HTTPException(409,"Refund exceeds captured sale amount")
    ret=PharmacySaleReturn(tenant_id=tenant_id,sale_id=sale.id,return_number="RET-"+uuid4().hex[:12].upper(),
        cash_session_id=refund_session.id if refund_session else None,
        refund_total=total_refund,client_request_id=payload.client_request_id,reason=payload.reason.strip(),refund_method=payload.refund_method,restocked=0,processed_by_id=user.id)
    db.add(ret);db.flush()
    for line,quantity,amount in prepared:
        line.returned_quantity+=quantity
        db.add(PharmacySaleReturnLine(tenant_id=tenant_id,return_id=ret.id,sale_line_id=line.id,quantity=quantity,refund_amount=amount))
    if Decimal(str(prior_refunds))+total_refund>=Decimal(str(sale.total)):sale.status="refunded"
    else:sale.status="partially_refunded"
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        prior=db.query(PharmacySaleReturn).filter_by(tenant_id=tenant_id,client_request_id=payload.client_request_id).first()
        if prior and prior.sale_id==sale_id:
            if not _return_matches_request(prior, payload, db):
                raise HTTPException(409,"Idempotency key was already used with a different return payload")
            prior_sale=db.query(PharmacySale).filter_by(id=prior.sale_id,tenant_id=tenant_id).first()
            if prior_sale and prior_sale.patient_id:
                log_phi(db,user_id=user.id,patient_id=prior_sale.patient_id,action="view",resource="pharmacy_sale_return",resource_id=prior.id,tenant_id=tenant_id,request=request)
            return {"id":prior.id,"return_number":prior.return_number,"sale_id":prior.sale_id,"refund_total":str(prior.refund_total),"refund_method":prior.refund_method,"restocked":False,"reason":prior.reason,"created_at":prior.created_at}
        raise HTTPException(409,"Return request conflicted; verify the result before retrying")
    db.refresh(ret)
    if sale.patient_id:log_phi(db,user_id=user.id,patient_id=sale.patient_id,action="update",resource="pharmacy_sale_return",resource_id=ret.id,tenant_id=tenant_id,request=request)
    log_activity(db,user_id=user.id,action="pharmacy.pos.sale.return",entity="pharmacy_sale_return",entity_id=ret.id,
        metadata={"sale_id":sale.id,"refund_total":str(total_refund),"restocked":False},request=request)
    return {"id":ret.id,"return_number":ret.return_number,"sale_id":sale.id,"refund_total":str(ret.refund_total),
        "refund_method":ret.refund_method,"cash_session_id":ret.cash_session_id,"restocked":False,"reason":ret.reason,"created_at":ret.created_at}

@router.get("/reports/profitability",dependencies=[READ])
def profitability_report(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db:Session=Depends(get_db),
    user:User=Depends(get_current_active_user),
):
    tenant_id=_tenant(user)
    if date_from and date_to and date_to<date_from:
        raise HTTPException(422,"date_to cannot precede date_from")
    q=db.query(
        PharmacySale.currency,
        PharmacySaleLine.product_id,
        PharmacySaleLine.product_name,
        func.coalesce(func.sum(PharmacySaleLine.quantity),0).label("quantity"),
        func.coalesce(func.sum(PharmacySaleLine.line_subtotal),0).label("revenue"),
        func.coalesce(func.sum(PharmacySaleLine.line_cost),0).label("cost"),
    ).join(PharmacySale,PharmacySale.id==PharmacySaleLine.sale_id).filter(
        PharmacySaleLine.tenant_id==tenant_id,PharmacySale.tenant_id==tenant_id,
        PharmacySale.status!="void",
    )
    if date_from:q=q.filter(PharmacySale.created_at>=datetime.combine(date_from,datetime.min.time(),tzinfo=timezone.utc))
    if date_to:q=q.filter(PharmacySale.created_at<datetime.combine(date_to,datetime.min.time(),tzinfo=timezone.utc)+timedelta(days=1))
    rows=q.group_by(PharmacySale.currency,PharmacySaleLine.product_id,PharmacySaleLine.product_name).order_by(
        PharmacySale.currency,PharmacySaleLine.product_name).all()
    refund_query=db.query(PharmacySale.currency,func.coalesce(func.sum(PharmacySaleReturn.refund_total),0)).join(
        PharmacySale,PharmacySale.id==PharmacySaleReturn.sale_id
    ).filter(PharmacySaleReturn.tenant_id==tenant_id,PharmacySale.tenant_id==tenant_id)
    if date_from:refund_query=refund_query.filter(PharmacySaleReturn.created_at>=datetime.combine(date_from,datetime.min.time(),tzinfo=timezone.utc))
    if date_to:refund_query=refund_query.filter(PharmacySaleReturn.created_at<datetime.combine(date_to,datetime.min.time(),tzinfo=timezone.utc)+timedelta(days=1))
    refund_by_currency={currency:Decimal(str(amount or 0)) for currency,amount in refund_query.group_by(PharmacySale.currency).all()}
    totals={}
    items=[]
    for row in rows:
        revenue=Decimal(str(row.revenue));cost=Decimal(str(row.cost));currency=row.currency
        current=totals.setdefault(currency,{"revenue_before_returns":Decimal("0"),"cost_of_goods_sold":Decimal("0")})
        current["revenue_before_returns"]+=revenue;current["cost_of_goods_sold"]+=cost
        items.append({"currency":currency,"product_id":row.product_id,"product_name":row.product_name,
            "quantity_gross_before_returns":str(row.quantity),"revenue_before_returns":str(_money(revenue)),
            "cost_of_goods_sold":str(_money(cost)),
            "gross_profit_before_returns":str(_money(revenue-cost))})
    for currency,values in totals.items():
        revenue=values["revenue_before_returns"];cost=values["cost_of_goods_sold"]
        values["revenue_before_returns"]=str(_money(revenue))
        values["cost_of_goods_sold"]=str(_money(cost))
        values["gross_profit_before_returns"]=str(_money(revenue-cost))
        values["refunds_recorded"]=str(_money(refund_by_currency.get(currency,Decimal("0"))))
    for currency,refund in refund_by_currency.items():
        if currency not in totals:
            totals[currency]={"revenue_before_returns":"0.00","cost_of_goods_sold":"0.00",
                "gross_profit_before_returns":"0.00","refunds_recorded":str(_money(refund))}
    return {"date_from":date_from,"date_to":date_to,"totals_by_currency":totals,"products":items,
        "note":"Gross profit is before returns and excludes operating expenses. Refunds are reported separately. No values are combined across currencies."}


@router.get("/sales/{sale_id}",dependencies=[READ])
def get_sale(sale_id:int,request:Request,db:Session=Depends(get_db),user:User=Depends(get_current_active_user)):
    sale=db.query(PharmacySale).filter_by(id=sale_id,tenant_id=_tenant(user)).first()
    if not sale:raise HTTPException(404,"Sale not found")
    if sale.patient_id:log_phi(db,user_id=user.id,patient_id=sale.patient_id,action="view",resource="pharmacy_sale",resource_id=sale.id,tenant_id=sale.tenant_id,request=request)
    return _sale_out(sale,db)
