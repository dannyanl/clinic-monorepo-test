import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from xml.sax.saxutils import escape
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload
from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.phi_audit import log_phi
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, Patient, PatientInsurance, User
from app.models.clinic_billing import ClinicInvoice, ClinicInvoiceItem, ClinicInvoicePayment, InsuranceClaim
from app.schemas.clinic_billing import InvoiceCreate, InvoiceOut, InvoicePaymentCreate, InsuranceClaimCreate, InsuranceClaimOut, InsuranceClaimUpdate

router = APIRouter()
CENT = Decimal("0.01")

def _money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)

def _invoice_query(db: Session, user: User):
    block_superadmin_phi(user)
    return db.query(ClinicInvoice).options(
        joinedload(ClinicInvoice.items), joinedload(ClinicInvoice.patient).joinedload(Patient.user)
    ).filter(
        ClinicInvoice.tenant_id.in_(tenant_scope_ids(user, db))
    )

def _invoice_out(invoice: ClinicInvoice) -> dict:
    return {
        "id": invoice.id, "tenant_id": invoice.tenant_id, "patient_id": invoice.patient_id,
        "appointment_id": invoice.appointment_id, "invoice_number": invoice.invoice_number,
        "currency": invoice.currency, "status": invoice.status, "subtotal": invoice.subtotal,
        "tax_total": invoice.tax_total, "discount_total": invoice.discount_total,
        "total": invoice.total, "amount_paid": invoice.amount_paid,
        "issue_date": invoice.issue_date, "due_date": invoice.due_date,
        "notes": invoice.notes, "created_at": invoice.created_at, "items": invoice.items,
    }

@router.post("", response_model=InvoiceOut, status_code=201,
             dependencies=[Depends(require_permission("payments", "write", "admin", "receptionist"))])
def create_invoice(payload: InvoiceCreate, request: Request,
                   user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    tenant_ids = tenant_scope_ids(user, db)
    patient = db.query(Patient).filter(
        Patient.id == payload.patient_id, Patient.tenant_id.in_(tenant_ids),
        Patient.deleted_at.is_(None),
        Patient.user.has(User.deleted_at.is_(None) & (User.tenant_id == Patient.tenant_id)),
    ).first()
    if not patient:
        raise HTTPException(404, "Patient not found")
    appointment = None
    if payload.appointment_id is not None:
        appointment = db.query(Appointment).filter(
            Appointment.id == payload.appointment_id, Appointment.tenant_id.in_(tenant_ids),
            Appointment.patient_id == patient.id, Appointment.deleted_at.is_(None),
        ).first()
        if not appointment:
            raise HTTPException(404, "Appointment not found for this patient")
    issue_date = payload.issue_date or date.today()
    if payload.due_date and payload.due_date < issue_date:
        raise HTTPException(422, "Due date cannot be earlier than issue date")
    subtotal = Decimal("0.00")
    tax_total = Decimal("0.00")
    items = []
    for item in payload.items:
        line_subtotal = _money(item.quantity * item.unit_price)
        line_tax = _money(line_subtotal * item.tax_rate / Decimal("100"))
        subtotal += line_subtotal
        tax_total += line_tax
        items.append(ClinicInvoiceItem(
            description=item.description.strip(), quantity=item.quantity,
            unit_price=_money(item.unit_price), tax_rate=item.tax_rate,
            line_subtotal=line_subtotal, line_tax=line_tax,
            line_total=line_subtotal + line_tax,
        ))
    subtotal, tax_total = _money(subtotal), _money(tax_total)
    discount = _money(payload.discount_total)
    total = _money(subtotal + tax_total - discount)
    if total < 0:
        raise HTTPException(422, "Discount cannot exceed subtotal plus tax")
    invoice = ClinicInvoice(
        tenant_id=patient.tenant_id, patient_id=patient.id,
        appointment_id=appointment.id if appointment else None,
        invoice_number=f"CL-{patient.tenant_id}-{uuid.uuid4().hex[:10].upper()}",
        currency=payload.currency.upper(), status="issued", subtotal=subtotal,
        tax_total=tax_total, discount_total=discount, total=total,
        amount_paid=Decimal("0.00"), issue_date=issue_date,
        due_date=payload.due_date, notes=payload.notes, created_by_id=user.id, items=items,
    )
    db.add(invoice)
    db.flush()
    log_phi(db, user_id=user.id, patient_id=patient.id, action="create",
            resource="clinic_invoice", resource_id=invoice.id,
            tenant_id=patient.tenant_id, request=request)
    db.commit()
    db.refresh(invoice)
    return _invoice_out(invoice)

@router.get("", response_model=list[InvoiceOut],
            dependencies=[Depends(require_permission("payments", "read", "admin", "receptionist"))])
def list_invoices(request: Request, status: str | None = None, page: int = 1, page_size: int = 50,
                  user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    if page < 1 or page_size < 1 or page_size > 200:
        raise HTTPException(400, "Invalid pagination")
    query = _invoice_query(db, user)
    if status:
        if status not in {"draft", "issued", "partially_paid", "paid", "overdue", "void"}:
            raise HTTPException(400, "Invalid invoice status")
        query = query.filter(ClinicInvoice.status == status)
    rows = query.order_by(ClinicInvoice.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    for row in rows:
        log_phi(db, user_id=user.id, patient_id=row.patient_id, action="read",
                resource="clinic_invoice", resource_id=row.id, tenant_id=row.tenant_id, request=request)
    return [_invoice_out(row) for row in rows]

@router.get("/{invoice_id}", response_model=InvoiceOut,
            dependencies=[Depends(require_permission("payments", "read", "admin", "receptionist"))])
def get_invoice(invoice_id: int, request: Request, user: User = Depends(get_current_active_user),
                db: Session = Depends(get_db)):
    invoice = _invoice_query(db, user).filter(ClinicInvoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    log_phi(db, user_id=user.id, patient_id=invoice.patient_id, action="read",
            resource="clinic_invoice", resource_id=invoice.id, tenant_id=invoice.tenant_id, request=request)
    return _invoice_out(invoice)

@router.get("/{invoice_id}/pdf",
            dependencies=[Depends(require_permission("payments", "read", "admin", "receptionist"))])
def download_invoice_pdf(invoice_id: int, request: Request, user: User = Depends(get_current_active_user),
                         db: Session = Depends(get_db)):
    invoice = _invoice_query(db, user).filter(ClinicInvoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    log_phi(db, user_id=user.id, patient_id=invoice.patient_id, action="export",
            resource="clinic_invoice_pdf", resource_id=invoice.id,
            tenant_id=invoice.tenant_id, request=request)
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    buffer = BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=18*mm,
                                 leftMargin=18*mm, topMargin=18*mm, bottomMargin=18*mm)
    styles = getSampleStyleSheet()
    patient_name = escape(invoice.patient.user.full_name or "Patient")
    story = [
        Paragraph("CLINICAL INVOICE", styles["Title"]),
        Paragraph(f"Invoice: {escape(invoice.invoice_number)}", styles["Normal"]),
        Paragraph(f"Patient: {patient_name} (#{invoice.patient_id})", styles["Normal"]),
        Paragraph(f"Issue date: {invoice.issue_date.isoformat()}", styles["Normal"]),
        Paragraph(f"Due date: {invoice.due_date.isoformat() if invoice.due_date else '—'}", styles["Normal"]),
        Spacer(1, 8*mm),
    ]
    rows = [["Description", "Qty", "Unit price", "Tax", "Line total"]]
    for item in invoice.items:
        rows.append([
            Paragraph(escape(item.description), styles["BodyText"]),
            str(item.quantity), f"{invoice.currency} {item.unit_price:.2f}",
            f"{item.tax_rate:.2f}%", f"{invoice.currency} {item.line_total:.2f}",
        ])
    table = Table(rows, repeatRows=1, colWidths=[75*mm, 15*mm, 30*mm, 20*mm, 35*mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF5")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#1F2937")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.extend([table, Spacer(1, 8*mm)])
    totals = [
        ["Subtotal", f"{invoice.currency} {invoice.subtotal:.2f}"],
        ["Tax", f"{invoice.currency} {invoice.tax_total:.2f}"],
        ["Discount", f"-{invoice.currency} {invoice.discount_total:.2f}"],
        ["Total", f"{invoice.currency} {invoice.total:.2f}"],
        ["Paid", f"{invoice.currency} {invoice.amount_paid:.2f}"],
        ["Balance due", f"{invoice.currency} {_money(invoice.total - invoice.amount_paid):.2f}"],
        ["Status", invoice.status.replace("_", " ").title()],
    ]
    summary = Table(totals, colWidths=[120*mm, 55*mm], hAlign="RIGHT")
    summary.setStyle(TableStyle([
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, 3), (-1, 3), 0.8, colors.HexColor("#64748B")),
        ("FONTNAME", (0, 3), (-1, 3), "Helvetica-Bold"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(summary)
    if invoice.notes:
        story.extend([Spacer(1, 6*mm), Paragraph(f"Notes: {escape(invoice.notes)}", styles["BodyText"])])
    document.build(story)
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{invoice.invoice_number}.pdf"'})

@router.post("/{invoice_id}/payments", status_code=201,
             dependencies=[Depends(require_permission("payments", "write", "admin", "receptionist"))])
def record_invoice_payment(invoice_id: int, payload: InvoicePaymentCreate, request: Request,
                            user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    invoice = db.query(ClinicInvoice).filter(
        ClinicInvoice.id == invoice_id, ClinicInvoice.tenant_id.in_(tenant_scope_ids(user, db))
    ).with_for_update().first()
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    if invoice.status == "void":
        raise HTTPException(409, "Voided invoices cannot receive payments")
    if payload.amount > invoice.total - invoice.amount_paid:
        raise HTTPException(409, "Payment exceeds the outstanding balance")
    payment = ClinicInvoicePayment(
        invoice_id=invoice.id, amount=_money(payload.amount), currency=invoice.currency,
        method=payload.method, reference=payload.reference, received_by_id=user.id,
    )
    invoice.amount_paid = _money(invoice.amount_paid + payload.amount)
    invoice.status = "paid" if invoice.amount_paid == invoice.total else "partially_paid"
    db.add(payment)
    log_phi(db, user_id=user.id, patient_id=invoice.patient_id, action="update",
            resource="clinic_invoice_payment", resource_id=invoice.id,
            tenant_id=invoice.tenant_id, request=request)
    db.commit()
    return {"invoice_id": invoice.id, "status": invoice.status,
            "amount_paid": invoice.amount_paid, "balance_due": _money(invoice.total - invoice.amount_paid)}

@router.get("/{invoice_id}/claims", response_model=list[InsuranceClaimOut],
            dependencies=[Depends(require_permission("payments", "read", "admin", "receptionist"))])
def list_insurance_claims(invoice_id: int, request: Request, user: User = Depends(get_current_active_user),
                         db: Session = Depends(get_db)):
    invoice = _invoice_query(db, user).filter(ClinicInvoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    claims = db.query(InsuranceClaim).filter(
        InsuranceClaim.invoice_id == invoice.id, InsuranceClaim.tenant_id == invoice.tenant_id
    ).order_by(InsuranceClaim.created_at.desc()).all()
    for claim in claims:
        log_phi(db, user_id=user.id, patient_id=invoice.patient_id, action="read",
                resource="insurance_claim", resource_id=claim.id, tenant_id=invoice.tenant_id, request=request)
    return claims

@router.post("/{invoice_id}/void", status_code=200,
             dependencies=[Depends(require_permission("payments", "write", "admin"))])
def void_invoice(invoice_id: int, request: Request, user: User = Depends(get_current_active_user),
                 db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    invoice = db.query(ClinicInvoice).filter(
        ClinicInvoice.id == invoice_id, ClinicInvoice.tenant_id.in_(tenant_scope_ids(user, db))
    ).with_for_update().first()
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    if invoice.status == "void":
        raise HTTPException(409, "Invoice is already void")
    active_claim = db.query(InsuranceClaim.id).filter(
        InsuranceClaim.invoice_id == invoice.id,
        InsuranceClaim.status.notin_({"rejected", "cancelled", "paid"}),
    ).first()
    if invoice.amount_paid > 0 or active_claim:
        raise HTTPException(409, "Invoices with payments or active insurance claims cannot be voided")
    invoice.status = "void"
    log_phi(db, user_id=user.id, patient_id=invoice.patient_id, action="update",
            resource="clinic_invoice", resource_id=invoice.id, tenant_id=invoice.tenant_id, request=request)
    db.commit()
    return {"id": invoice.id, "status": invoice.status}

@router.post("/{invoice_id}/claims", response_model=InsuranceClaimOut, status_code=201,
             dependencies=[Depends(require_permission("payments", "write", "admin", "receptionist"))])
def create_insurance_claim(invoice_id: int, payload: InsuranceClaimCreate, request: Request,
                           user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    # Serialize claim allocation against concurrent payments and other claims.
    invoice = db.query(ClinicInvoice).filter(
        ClinicInvoice.id == invoice_id,
        ClinicInvoice.tenant_id.in_(tenant_scope_ids(user, db)),
    ).with_for_update().first()
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    if invoice.status == "void":
        raise HTTPException(409, "Voided invoices cannot receive insurance claims")
    coverage = db.query(PatientInsurance).filter(
        PatientInsurance.id == payload.patient_insurance_id,
        PatientInsurance.patient_id == invoice.patient_id,
    ).first()
    if not coverage:
        raise HTTPException(404, "Patient coverage not found")
    existing_claims = db.query(func.coalesce(func.sum(InsuranceClaim.amount_claimed), 0)).filter(
        InsuranceClaim.invoice_id == invoice.id,
        InsuranceClaim.status.notin_({"rejected", "cancelled", "paid"}),
    ).scalar() or Decimal("0.00")
    if payload.amount_claimed > invoice.total - invoice.amount_paid - existing_claims:
        raise HTTPException(409, "Claim exceeds the unallocated outstanding balance")
    if db.query(InsuranceClaim.id).filter(
        InsuranceClaim.tenant_id == invoice.tenant_id,
        InsuranceClaim.claim_number == payload.claim_number.strip(),
    ).first():
        raise HTTPException(409, "Claim number already exists in this clinic")
    claim = InsuranceClaim(
        tenant_id=invoice.tenant_id, invoice_id=invoice.id,
        patient_insurance_id=coverage.id, claim_number=payload.claim_number.strip(),
        amount_claimed=_money(payload.amount_claimed), amount_approved=Decimal("0.00"), status="draft",
    )
    db.add(claim)
    db.flush()
    log_phi(db, user_id=user.id, patient_id=invoice.patient_id, action="create",
            resource="insurance_claim", resource_id=claim.id, tenant_id=invoice.tenant_id, request=request)
    db.commit()
    db.refresh(claim)
    return claim

@router.patch("/claims/{claim_id}", response_model=InsuranceClaimOut,
              dependencies=[Depends(require_permission("payments", "write", "admin", "receptionist"))])
def update_insurance_claim(claim_id: int, payload: InsuranceClaimUpdate, request: Request,
                           user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    claim = db.query(InsuranceClaim).filter(
        InsuranceClaim.id == claim_id, InsuranceClaim.tenant_id.in_(tenant_scope_ids(user, db))
    ).with_for_update().first()
    if not claim:
        raise HTTPException(404, "Claim not found")
    transitions = {
        "draft": {"submitted", "cancelled"},
        "submitted": {"accepted", "partially_approved", "rejected", "cancelled"},
        "accepted": {"paid", "partially_approved"},
        "partially_approved": {"paid", "rejected"},
        "rejected": set(), "paid": set(), "cancelled": set(),
    }
    if payload.status not in transitions.get(claim.status, set()):
        raise HTTPException(409, "Invalid insurance claim status transition")
    if payload.amount_approved > claim.amount_claimed:
        raise HTTPException(422, "Approved amount exceeds the claimed amount")
    if payload.status in {"accepted", "partially_approved", "paid"} and payload.amount_approved <= 0:
        raise HTTPException(422, "Approved amount must be positive")
    if payload.status == "paid":
        invoice = claim.invoice
        if payload.amount_approved > invoice.total - invoice.amount_paid:
            raise HTTPException(409, "Approved claim amount exceeds the invoice balance")
        invoice.amount_paid = _money(invoice.amount_paid + payload.amount_approved)
        invoice.status = "paid" if invoice.amount_paid == invoice.total else "partially_paid"
        db.add(ClinicInvoicePayment(
            invoice_id=invoice.id, amount=_money(payload.amount_approved), currency=invoice.currency,
            method="insurance", reference=payload.payer_reference, received_by_id=user.id,
        ))
    claim.status = payload.status
    claim.amount_approved = _money(payload.amount_approved)
    claim.payer_reference = payload.payer_reference
    claim.response_notes = payload.response_notes
    now = datetime.now(timezone.utc)
    if payload.status == "submitted":
        claim.submitted_at = now
    if payload.status in {"paid", "rejected", "cancelled"}:
        claim.resolved_at = now
    log_phi(db, user_id=user.id, patient_id=claim.invoice.patient_id, action="update",
            resource="insurance_claim", resource_id=claim.id, tenant_id=claim.tenant_id, request=request)
    db.commit()
    db.refresh(claim)
    return claim


# ---- Appointment-to-invoice workflow bridge ----
from pydantic import BaseModel, Field


class AppointmentInvoiceCreate(BaseModel):
    service_ids: list[int] = Field(default_factory=list, max_length=30)
    tax_rate: Decimal = Field(default=Decimal("0.00"), ge=0, le=100, max_digits=5, decimal_places=2)
    discount_total: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2)
    due_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


@router.post("/from-appointment/{appointment_id}", response_model=InvoiceOut, status_code=201,
             dependencies=[Depends(require_permission("payments", "write", "admin", "receptionist"))])
def create_invoice_from_appointment(
    appointment_id: int, payload: AppointmentInvoiceCreate, request: Request,
    user: User = Depends(get_current_active_user), db: Session = Depends(get_db),
):
    """Create one immutable-price invoice from active clinic services for a completed appointment."""
    from app.models import ClinicService

    block_superadmin_phi(user)
    tenant_ids = tenant_scope_ids(user, db)
    appointment = db.query(Appointment).filter(
        Appointment.id == appointment_id,
        Appointment.tenant_id.in_(tenant_ids),
        Appointment.deleted_at.is_(None),
    ).with_for_update().first()
    if not appointment:
        raise HTTPException(404, "Appointment not found")
    if appointment.status != "completed":
        raise HTTPException(409, "An invoice can only be created after the appointment is completed")
    if (not appointment.patient or appointment.patient.deleted_at is not None
            or appointment.patient.tenant_id != appointment.tenant_id
            or not appointment.doctor or appointment.doctor.tenant_id != appointment.tenant_id):
        raise HTTPException(404, "Appointment not found")
    if db.query(ClinicInvoice.id).filter(
        ClinicInvoice.tenant_id == appointment.tenant_id,
        ClinicInvoice.appointment_id == appointment.id,
    ).first():
        raise HTTPException(409, "An invoice already exists for this appointment")

    # When the appointment carries a booking-time service snapshot, it is the
    # default billable line. Its saved name/price/currency survive catalog edits
    # or archival. Explicit service_ids remain available for extra line items.
    service_ids = payload.service_ids
    if len(set(service_ids)) != len(service_ids):
        raise HTTPException(422, "Duplicate service IDs are not allowed")
    services = []
    if service_ids:
        services = db.query(ClinicService).filter(
            ClinicService.id.in_(service_ids),
            ClinicService.tenant_id == appointment.tenant_id,
            ClinicService.is_active.is_(True),
        ).all()
        if len(services) != len(service_ids):
            raise HTTPException(404, "One or more active clinic services were not found")
    has_snapshot = (
        appointment.clinic_service_name_snapshot
        and appointment.clinic_service_price_snapshot is not None
        and appointment.clinic_service_currency_snapshot
    )
    if not services and not has_snapshot:
        raise HTTPException(422, "Select at least one service; this appointment has no saved catalog service")
    currencies = {service.currency.upper() for service in services}
    if has_snapshot:
        currencies.add(appointment.clinic_service_currency_snapshot.upper())
    if len(currencies) != 1:
        raise HTTPException(409, "All invoiced services must use the same currency")

    invoice_items = []
    subtotal = Decimal("0.00")
    tax_total = Decimal("0.00")
    lines = []
    if has_snapshot:
        lines.append((
            appointment.clinic_service_name_snapshot,
            Decimal(appointment.clinic_service_price_snapshot),
        ))
    lines.extend((service.name, Decimal(service.price)) for service in services)
    for description, price in lines:
        unit_price = _money(price)
        line_tax = _money(unit_price * payload.tax_rate / Decimal("100"))
        subtotal += unit_price
        tax_total += line_tax
        invoice_items.append(ClinicInvoiceItem(
            description=description[:255], quantity=Decimal("1.00"),
            unit_price=unit_price, tax_rate=payload.tax_rate,
            line_subtotal=unit_price, line_tax=line_tax,
            line_total=unit_price + line_tax,
        ))
    subtotal, tax_total = _money(subtotal), _money(tax_total)
    discount = _money(payload.discount_total)
    total = _money(subtotal + tax_total - discount)
    if total < 0:
        raise HTTPException(422, "Discount cannot exceed subtotal plus tax")
    issue_date = date.today()
    if payload.due_date and payload.due_date < issue_date:
        raise HTTPException(422, "Due date cannot be earlier than issue date")

    invoice = ClinicInvoice(
        tenant_id=appointment.tenant_id, patient_id=appointment.patient_id,
        appointment_id=appointment.id,
        invoice_number=f"CL-{appointment.tenant_id}-{uuid.uuid4().hex[:10].upper()}",
        currency=next(iter(currencies)), status="issued",
        subtotal=subtotal, tax_total=tax_total, discount_total=discount,
        total=total, amount_paid=Decimal("0.00"), issue_date=issue_date,
        due_date=payload.due_date, notes=payload.notes, created_by_id=user.id,
        items=invoice_items,
    )
    db.add(invoice)
    db.flush()
    log_phi(
        db, user_id=user.id, patient_id=appointment.patient_id, action="create",
        resource="clinic_invoice", resource_id=invoice.id,
        tenant_id=appointment.tenant_id, request=request,
    )
    db.commit()
    db.refresh(invoice)
    return _invoice_out(invoice)
