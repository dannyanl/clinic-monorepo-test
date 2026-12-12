"""
Medical Certificates endpoint.
Doctors issue certificates after consultations (work fitness, sick leave, sport, etc.).
All records are tenant-scoped; superadmin is blocked from PHI.
"""
import html
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.phi_audit import log_phi, log_phi_batch
from app.core.tenant_guard import assert_own_tenant, block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, AppointmentStatus, Doctor, MedicalCertificate, Patient, Tenant, User
from app.schemas.ehr import CERTIFICATE_TYPES, CertificateCreate, CertificateOut, CertificateUpdate

router = APIRouter()


def _escape_html(value: object) -> str:
    """Escape untrusted values before inserting them into certificate HTML."""
    return html.escape(str(value), quote=True)


def _doctor_for(user: User, db: Session) -> Doctor:
    if user.role != Role.DOCTOR:
        raise HTTPException(403, "Only doctors can issue certificates")
    doc = db.query(Doctor).filter(Doctor.user_id == user.id).first()
    if not doc:
        raise HTTPException(403, "Doctor profile not found")
    assert_own_tenant(user, doc.tenant_id, db)
    return doc


def _load_cert(cert_id: int, db: Session, user: User) -> MedicalCertificate:
    cert = db.get(MedicalCertificate, cert_id, options=[
        joinedload(MedicalCertificate.patient).joinedload(Patient.user),
        joinedload(MedicalCertificate.doctor).joinedload(Doctor.user),
    ])
    if not cert:
        raise HTTPException(404, "Certificate not found")
    assert_own_tenant(user, cert.tenant_id, db)
    if (
        not cert.patient or cert.patient.deleted_at is not None
        or cert.patient.tenant_id != cert.tenant_id
        or not cert.patient.user or cert.patient.user.deleted_at is not None
        or cert.patient.user.tenant_id != cert.patient.tenant_id
        or not cert.doctor or cert.doctor.tenant_id != cert.tenant_id
    ):
        raise HTTPException(404, "Certificate not found")
    return cert


def _to_out(cert: MedicalCertificate, tenant_name: str | None = None) -> CertificateOut:
    return CertificateOut(
        id=cert.id,
        patient_id=cert.patient_id,
        doctor_id=cert.doctor_id,
        appointment_id=cert.appointment_id,
        certificate_type=cert.certificate_type,
        purpose=cert.purpose,
        content=cert.content,
        valid_days=cert.valid_days,
        serial_number=cert.serial_number,
        is_revoked=cert.is_revoked,
        issued_at=cert.issued_at,
        expires_at=cert.expires_at,
        doctor_name=cert.doctor.user.full_name if cert.doctor and cert.doctor.user else None,
        patient_name=cert.patient.user.full_name if cert.patient and cert.patient.user else None,
        tenant_name=tenant_name,
    )


@router.get("", response_model=list[CertificateOut],
            dependencies=[Depends(require_permission("medical_records", "read",
                            Role.DOCTOR, Role.ADMIN, Role.RECEPTIONIST))])
def list_certificates(
    request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
    patient_id: int | None = Query(None),
):
    block_superadmin_phi(me)
    q = (
        db.query(MedicalCertificate)
        .join(Patient, MedicalCertificate.patient_id == Patient.id)
        .join(Doctor, MedicalCertificate.doctor_id == Doctor.id)
        .options(
            joinedload(MedicalCertificate.patient).joinedload(Patient.user),
            joinedload(MedicalCertificate.doctor).joinedload(Doctor.user),
        )
        .filter(
            MedicalCertificate.tenant_id.in_(tenant_scope_ids(me, db)),
            Patient.tenant_id == MedicalCertificate.tenant_id,
            Patient.deleted_at.is_(None),
            Patient.user.has(User.deleted_at.is_(None) & (User.tenant_id == Patient.tenant_id)),
            Doctor.tenant_id == MedicalCertificate.tenant_id,
        )
    )
    if patient_id:
        # Extra: verify the patient belongs to this clinic
        p = db.query(Patient).filter(
            Patient.id == patient_id, Patient.deleted_at.is_(None)
        ).first()
        if not p:
            raise HTTPException(404, "Patient not found")
        assert_own_tenant(me, p.tenant_id, db)
        q = q.filter(MedicalCertificate.patient_id == patient_id)
    if me.role == Role.DOCTOR:
        doc = db.query(Doctor).filter(Doctor.user_id == me.id).first()
        if not doc:
            raise HTTPException(403, "Doctor profile required")
        q = q.filter(MedicalCertificate.doctor_id == doc.id)
    rows = q.order_by(MedicalCertificate.issued_at.desc()).all()
    log_phi_batch(
        db, user_id=me.id, action="read", resource="medical_certificate",
        request=request,
        accesses=[
            {"patient_id": cert.patient_id, "tenant_id": cert.tenant_id, "resource_id": cert.id}
            for cert in rows
        ],
    )
    return [_to_out(c) for c in rows]


@router.post("", response_model=CertificateOut, status_code=201,
             dependencies=[Depends(require_permission("medical_records", "write", Role.DOCTOR))])
def create_certificate(
    payload: CertificateCreate,
    request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    block_superadmin_phi(me)
    doc = _doctor_for(me, db)

    # Verify patient is in same clinic
    p = db.query(Patient).filter(
        Patient.id == payload.patient_id,
        Patient.deleted_at.is_(None),
        Patient.tenant_id == doc.tenant_id,
        Patient.user.has(User.deleted_at.is_(None) & (User.tenant_id == Patient.tenant_id)),
    ).first()
    if not p:
        raise HTTPException(404, "Patient not found")
    assert_own_tenant(me, p.tenant_id, db)

    if payload.certificate_type not in CERTIFICATE_TYPES:
        raise HTTPException(400, "Invalid certificate type")
    if payload.valid_days is not None and not 1 <= payload.valid_days <= 3650:
        raise HTTPException(400, "valid_days must be between 1 and 3650")
    if payload.appointment_id is not None:
        appointment = db.query(Appointment).filter(
            Appointment.id == payload.appointment_id,
            Appointment.tenant_id == doc.tenant_id,
        ).first()
        if not appointment:
            raise HTTPException(404, "Appointment not found")
        if appointment.patient_id != p.id or appointment.doctor_id != doc.id:
            raise HTTPException(409, "Appointment does not match certificate patient and doctor")
        if appointment.status in {
            AppointmentStatus.CANCELLED.value, AppointmentStatus.NO_SHOW.value,
        }:
            raise HTTPException(409, "Cannot issue a certificate for a cancelled or missed appointment")

    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=payload.valid_days) if payload.valid_days else None
    serial = "CERT-" + uuid.uuid4().hex[:8].upper()

    cert = MedicalCertificate(
        tenant_id=doc.tenant_id,
        patient_id=payload.patient_id,
        doctor_id=doc.id,
        appointment_id=payload.appointment_id,
        certificate_type=payload.certificate_type,
        purpose=payload.purpose,
        content=payload.content,
        valid_days=payload.valid_days,
        serial_number=serial,
        issued_at=now,
        expires_at=expires,
    )
    db.add(cert)
    db.flush()
    log_phi(
        db, user_id=me.id, patient_id=p.id, action="create",
        resource="medical_certificate", resource_id=cert.id,
        tenant_id=cert.tenant_id, request=request,
    )
    db.refresh(cert)

    cert = db.execute(
        select(MedicalCertificate).options(
            joinedload(MedicalCertificate.patient).joinedload(Patient.user),
            joinedload(MedicalCertificate.doctor).joinedload(Doctor.user),
        ).where(MedicalCertificate.id == cert.id)
    ).scalar_one()

    tenant = db.get(Tenant, me.tenant_id) if me.tenant_id else None
    return _to_out(cert, tenant_name=tenant.name if tenant else None)


@router.get("/{cert_id}", response_model=CertificateOut,
            dependencies=[Depends(require_permission("medical_records", "read",
                            Role.DOCTOR, Role.ADMIN, Role.RECEPTIONIST, Role.PATIENT))])
def get_certificate(
    cert_id: int,
    request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    block_superadmin_phi(me)
    cert = _load_cert(cert_id, db, me)
    if me.role == Role.PATIENT:
        p = db.query(Patient).filter(
            Patient.user_id == me.id, Patient.tenant_id == me.tenant_id,
            Patient.deleted_at.is_(None),
        ).first()
        if not p or p.id != cert.patient_id:
            raise HTTPException(403, "Forbidden")
    elif me.role == Role.DOCTOR:
        doc = db.query(Doctor).filter(Doctor.user_id == me.id).first()
        if not doc or doc.id != cert.doctor_id:
            raise HTTPException(403, "Doctors may only view their own certificates")
    log_phi(
        db, user_id=me.id, patient_id=cert.patient_id, action="view",
        resource="medical_certificate", resource_id=cert.id,
        tenant_id=cert.tenant_id, request=request,
    )
    tenant = db.get(Tenant, cert.tenant_id) if cert.tenant_id else None
    return _to_out(cert, tenant_name=tenant.name if tenant else None)


@router.patch("/{cert_id}", response_model=CertificateOut,
              dependencies=[Depends(require_permission("medical_records", "write",
                              Role.DOCTOR, Role.ADMIN))])
def update_certificate(
    cert_id: int,
    payload: CertificateUpdate,
    request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    block_superadmin_phi(me)
    cert = _load_cert(cert_id, db, me)
    # Only the issuing doctor or admin can update
    if me.role == Role.DOCTOR:
        doc = db.query(Doctor).filter(Doctor.user_id == me.id).first()
        if not doc or doc.id != cert.doctor_id:
            raise HTTPException(403, "You can only modify your own certificates")

    data = payload.model_dump(exclude_unset=True)
    if "is_revoked" in data and data["is_revoked"]:
        cert.is_revoked = True
    for k in ("content", "purpose", "valid_days"):
        if k in data:
            setattr(cert, k, data[k])
    log_phi(
        db, user_id=me.id, patient_id=cert.patient_id, action="edit",
        resource="medical_certificate", resource_id=cert.id,
        tenant_id=cert.tenant_id, request=request,
    )
    db.refresh(cert)
    cert = _load_cert(cert_id, db, me)
    tenant = db.get(Tenant, cert.tenant_id) if cert.tenant_id else None
    return _to_out(cert, tenant_name=tenant.name if tenant else None)


@router.post("/{cert_id}/revoke", response_model=CertificateOut,
             dependencies=[Depends(require_permission("medical_records", "write",
                             Role.DOCTOR, Role.ADMIN))])
def revoke_certificate(
    cert_id: int,
    request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    block_superadmin_phi(me)
    cert = _load_cert(cert_id, db, me)
    if me.role == Role.DOCTOR:
        doc = db.query(Doctor).filter(Doctor.user_id == me.id).first()
        if not doc or doc.id != cert.doctor_id:
            raise HTTPException(403, "Doctors may only revoke their own certificates")
    cert.is_revoked = True
    log_phi(
        db, user_id=me.id, patient_id=cert.patient_id, action="edit",
        resource="medical_certificate_revoke", resource_id=cert.id,
        tenant_id=cert.tenant_id, request=request,
    )
    cert = _load_cert(cert_id, db, me)
    return _to_out(cert)


@router.get("/{cert_id}/html", response_class=HTMLResponse,
            dependencies=[Depends(require_permission("medical_records", "read",
                            Role.DOCTOR, Role.ADMIN, Role.RECEPTIONIST, Role.PATIENT))])
def certificate_html(
    cert_id: int,
    request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    """Return a printable HTML version of the certificate."""
    block_superadmin_phi(me)
    cert = _load_cert(cert_id, db, me)
    if me.role == Role.PATIENT:
        p = db.query(Patient).filter(
            Patient.user_id == me.id, Patient.tenant_id == me.tenant_id,
            Patient.deleted_at.is_(None),
        ).first()
        if not p or p.id != cert.patient_id:
            raise HTTPException(403, "Forbidden")
    elif me.role == Role.DOCTOR:
        doc = db.query(Doctor).filter(Doctor.user_id == me.id).first()
        if not doc or doc.id != cert.doctor_id:
            raise HTTPException(403, "Doctors may only print their own certificates")

    tenant = db.get(Tenant, cert.tenant_id) if cert.tenant_id else None
    cert_type_label = CERTIFICATE_TYPES.get(cert.certificate_type, cert.certificate_type)
    issued_str = cert.issued_at.strftime("%d de %B de %Y") if cert.issued_at else "—"
    expires_str = cert.expires_at.strftime("%d de %B de %Y") if cert.expires_at else "—"
    revoked_banner = """
    <div style="background:#fee2e2;border:2px solid #ef4444;padding:12px;margin:16px 0;border-radius:8px;
                text-align:center;color:#991b1b;font-size:18px;font-weight:bold;">
      ⚠ CERTIFICADO REVOCADO — Sin validez oficial
    </div>""" if cert.is_revoked else ""

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <title>Certificado Médico — {html.escape(cert.serial_number, quote=True)}</title>
  <style>
    @media print {{ .no-print {{ display:none; }} }}
    body {{ font-family: 'Times New Roman', serif; margin: 0; padding: 40px; color: #1a1a1a; background: #fff; }}
    .header {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 3px double #1e3a5f; padding-bottom: 16px; margin-bottom: 24px; }}
    .clinic-name {{ font-size: 22px; font-weight: bold; color: #1e3a5f; }}
    .clinic-sub {{ font-size: 13px; color: #555; margin-top: 4px; }}
    .cert-title {{ font-size: 26px; font-weight: bold; text-align: center; letter-spacing: 2px; color: #1e3a5f; margin: 24px 0; text-transform: uppercase; }}
    .cert-type {{ text-align:center; font-size:14px; color:#555; margin-top:-16px; margin-bottom:24px; font-style:italic; }}
    .body-text {{ font-size: 15px; line-height: 1.9; text-align: justify; white-space: pre-wrap; }}
    .fields {{ background: #f8f9fa; border-left: 4px solid #1e3a5f; padding: 12px 16px; margin: 20px 0; border-radius: 0 8px 8px 0; }}
    .field-row {{ display: flex; gap: 12px; margin: 6px 0; font-size: 14px; }}
    .field-label {{ font-weight: bold; min-width: 140px; color: #374151; }}
    .field-val {{ color: #1a1a1a; }}
    .signature-area {{ margin-top: 60px; display: flex; justify-content: flex-end; }}
    .signature-box {{ text-align: center; width: 260px; }}
    .signature-line {{ border-top: 1px solid #1a1a1a; padding-top: 8px; margin-top: 60px; font-size: 13px; }}
    .serial {{ font-size: 11px; color: #888; text-align: center; margin-top: 40px; border-top: 1px solid #ddd; padding-top: 12px; }}
    .btn {{ display:inline-block;margin:0 8px 16px;padding:8px 20px;background:#1e3a5f;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:14px; }}
  </style>
</head>
<body>
  <div class="no-print" style="margin-bottom:16px;">
    <button class="btn" onclick="window.print()">🖨 Imprimir / Guardar PDF</button>
    <button class="btn" style="background:#6b7280;" onclick="window.close()">✕ Cerrar</button>
  </div>

  {revoked_banner}

  <div class="header">
    <div>
      <div class="clinic-name">{html.escape(tenant.name if tenant else 'Clinix Health', quote=True)}</div>
      <div class="clinic-sub">Sistema de Gestión Clínica</div>
    </div>
    <div style="text-align:right;font-size:13px;color:#555;">
      <div><strong>Serie:</strong> {html.escape(cert.serial_number, quote=True)}</div>
      <div><strong>Emitido:</strong> {issued_str}</div>
      {'<div><strong>Vence:</strong> ' + expires_str + '</div>' if cert.expires_at else ''}
    </div>
  </div>

  <div class="cert-title">Certificado Médico</div>
  <div class="cert-type">{html.escape(cert_type_label, quote=True)}</div>

  <div class="fields">
    <div class="field-row"><span class="field-label">Paciente:</span>
      <span class="field-val">{html.escape(cert.patient.user.full_name if cert.patient and cert.patient.user else '—', quote=True)}</span></div>
    <div class="field-row"><span class="field-label">Médico:</span>
      <span class="field-val">Dr/a. {html.escape(cert.doctor.user.full_name if cert.doctor and cert.doctor.user else '—', quote=True)}</span></div>
    {'<div class="field-row"><span class="field-label">Propósito:</span><span class="field-val">' + html.escape(cert.purpose, quote=True) + '</span></div>' if cert.purpose else ''}
    {'<div class="field-row"><span class="field-label">Válido por:</span><span class="field-val">' + str(cert.valid_days) + ' días</span></div>' if cert.valid_days else ''}
  </div>

  <div class="body-text">{html.escape(cert.content, quote=True)}</div>

  <div class="signature-area">
    <div class="signature-box">
      <div class="signature-line">
        Dr/a. {html.escape(cert.doctor.user.full_name if cert.doctor and cert.doctor.user else '—', quote=True)}<br>
        <span style="font-size:12px;color:#666;">Firma y sello del profesional</span>
      </div>
    </div>
  </div>

  <div class="serial">
    Documento emitido digitalmente | Serie: {html.escape(cert.serial_number, quote=True)} |
    Verificación: {html.escape(tenant.slug + '/' if tenant else '', quote=True)}{html.escape(cert.serial_number, quote=True)}
    {'| ⚠ REVOCADO' if cert.is_revoked else ''}
  </div>
</body>
</html>"""
    log_phi(
        db, user_id=me.id, patient_id=cert.patient_id, action="view",
        resource="medical_certificate_html", resource_id=cert.id,
        tenant_id=cert.tenant_id, request=request,
    )
    return HTMLResponse(
        content=html,
        headers={"Cache-Control": "no-store", "Pragma": "no-cache", "X-Content-Type-Options": "nosniff"},
    )
