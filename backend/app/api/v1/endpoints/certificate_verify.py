"""
Public certificate verification endpoint.

Anyone with a certificate serial number can check whether it is authentic,
currently valid, or has been revoked. This endpoint is intentionally
unauthenticated (it's meant to be used by employers, schools, etc. who
received a printed/PDF certificate) but returns NO patient-identifying
information (no patient name, DNI, diagnosis, or certificate content).
"""
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session, joinedload

from app.core.rate_limit import limiter
from app.database.database import get_db
from app.models import Doctor, MedicalCertificate, Tenant
from app.schemas.ehr import CERTIFICATE_TYPES, CertificateVerifyOut

router = APIRouter()

SERIAL_RE = re.compile(r"^CERT-[A-F0-9]{8}$")


@router.get("/{serial_number}", response_model=CertificateVerifyOut)
@limiter.limit("30/minute")
def verify_certificate(
    serial_number: str,
    request: Request,
    db: Session = Depends(get_db),
):
    serial = serial_number.strip().upper()

    # Validate format before touching the DB — avoids leaking timing / query
    # behavior for obviously malformed input and blocks injection attempts.
    if not SERIAL_RE.match(serial):
        return CertificateVerifyOut(found=False, serial_number=serial, status="not_found")

    cert = (
        db.query(MedicalCertificate)
        .options(joinedload(MedicalCertificate.doctor).joinedload(Doctor.user))
        .filter(MedicalCertificate.serial_number == serial)
        .first()
    )
    if not cert:
        return CertificateVerifyOut(found=False, serial_number=serial, status="not_found")

    now = datetime.now(timezone.utc)
    expires_at = cert.expires_at
    if expires_at and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if cert.is_revoked:
        status_ = "revoked"
    elif expires_at and expires_at < now:
        status_ = "expired"
    else:
        status_ = "valid"

    tenant = db.get(Tenant, cert.tenant_id) if cert.tenant_id else None

    return CertificateVerifyOut(
        found=True,
        serial_number=cert.serial_number,
        status=status_,
        certificate_type=cert.certificate_type,
        certificate_type_label=CERTIFICATE_TYPES.get(cert.certificate_type, cert.certificate_type),
        issued_at=cert.issued_at,
        expires_at=cert.expires_at,
        doctor_name=cert.doctor.user.full_name if cert.doctor and cert.doctor.user else None,
        tenant_name=tenant.name if tenant else None,
    )
