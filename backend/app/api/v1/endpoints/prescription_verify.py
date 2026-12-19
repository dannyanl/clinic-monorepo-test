from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, joinedload

from app.core.rate_limit import limiter
from app.database.database import get_db
from app.models import Doctor, MedicalRecord, Patient
from app.services import signed_links

router = APIRouter()


@router.get("/{token}")
@limiter.limit("30/minute")
def verify(token: str, request: Request, db: Session = Depends(get_db)):
    try:
        data = signed_links.verify(token, salt="rx.verify")
    except ValueError as e:
        raise HTTPException(400, str(e))
    rec = db.query(MedicalRecord).options(
        joinedload(MedicalRecord.doctor).joinedload(Doctor.user),
        joinedload(MedicalRecord.patient).joinedload(Patient.user),
    ).get(int(data["record_id"]))
    if not rec:
        raise HTTPException(404, "Not found")
    # The signed verification URL is a bearer capability and may be forwarded
    # or logged. Return authenticity metadata only, never patient identity or
    # medication names/dosages from this public endpoint.
    return JSONResponse(
        content={
            "valid": True,
            "issued_at": rec.created_at.isoformat() if rec.created_at else None,
            "doctor": rec.doctor.user.full_name if rec.doctor and rec.doctor.user else None,
            "license": rec.doctor.license_number if rec.doctor else None,
        },
        headers={"Cache-Control": "no-store", "Pragma": "no-cache", "X-Content-Type-Options": "nosniff"},
    )
