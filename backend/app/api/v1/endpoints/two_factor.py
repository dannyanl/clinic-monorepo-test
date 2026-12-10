import base64
import io

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user
from app.core.rate_limit import limiter
from app.database.database import get_db
from app.models import User
from app.services import totp_service

router = APIRouter()


class CodePayload(BaseModel):
    code: str = Field(..., pattern=r"^\d{6}$")


class DisablePayload(BaseModel):
    # Disabling accepts either a 6-digit TOTP or an 8-character recovery code.
    code: str = Field(..., pattern=r"^(?:\d{6}|[0-9a-fA-F]{8})$")


class SetupPayload(BaseModel):
    code: str | None = Field(default=None, pattern=r"^\d{6}$")


def _qr_response(uri: str):
    img = qrcode.make(uri)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


@router.post("/setup")
@limiter.limit("5/minute")
def setup(
    request: Request,
    payload: SetupPayload | None = None,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if user.role == "patient":
        raise HTTPException(403, "2FA is for staff only")
    try:
        row, uri, backup_codes = totp_service.setup(
            db, user, payload.code if payload else None
        )
    except ValueError as exc:
        raise HTTPException(403, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, "Authenticator encryption is not configured correctly") from exc
    buf = _qr_response(uri)
    return {
        "otpauth_url": uri,
        "qr_data_url": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
        # Recovery codes are returned only by this setup/rotation response.
        # They are never persisted in plaintext or exposed by GET /qr.
        "backup_codes": backup_codes,
    }


@router.get("/qr")
@limiter.limit("10/minute")
def qr(
    request: Request,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if user.role == "patient":
        raise HTTPException(403, "2FA is for staff only")
    try:
        row, uri = totp_service.get_setup(db, user)
    except RuntimeError as exc:
        raise HTTPException(503, "Authenticator encryption is not configured correctly") from exc
    if not row or not uri:
        raise HTTPException(404, "2FA setup not found")
    return StreamingResponse(_qr_response(uri), media_type="image/png")


@router.post("/confirm")
@limiter.limit("5/minute")
def confirm(
    request: Request,
    payload: CodePayload,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if user.role == "patient":
        raise HTTPException(403, "2FA is for staff only")
    try:
        valid = totp_service.confirm(db, user, payload.code)
    except RuntimeError as exc:
        raise HTTPException(503, "Authenticator encryption is not configured correctly") from exc
    if not valid:
        raise HTTPException(400, "Invalid code")
    return {"detail": "2FA enabled"}


@router.post("/disable")
@limiter.limit("5/minute")
def disable(
    request: Request,
    payload: DisablePayload,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if user.role == "patient":
        raise HTTPException(403, "2FA is for staff only")
    try:
        valid = totp_service.verify_code(db, user, payload.code)
    except RuntimeError as exc:
        raise HTTPException(503, "Authenticator encryption is not configured correctly") from exc
    if not valid:
        raise HTTPException(400, "Invalid code")
    totp_service.disable(db, user)
    return {"detail": "2FA disabled"}
