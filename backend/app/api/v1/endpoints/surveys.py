from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.phi_audit import log_phi
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, Patient, SurveyResponse, User

router = APIRouter()


class AnswerIn(BaseModel):
    nps_score: int = Field(ge=0, le=10)
    comments: str | None = Field(default=None, max_length=2000)


@router.get("/{token}")
def open_survey(token: str, db: Session = Depends(get_db)):
    s = db.query(SurveyResponse).filter(SurveyResponse.token == token).first()
    if not s:
        raise HTTPException(404, "Not found")
    return {"answered": s.answered_at is not None}


@router.post("/{token}/answer")
def answer(token: str, payload: AnswerIn, request: Request, db: Session = Depends(get_db)):
    s = db.query(SurveyResponse).filter(
        SurveyResponse.token == token
    ).with_for_update().first()
    if not s:
        raise HTTPException(404, "Not found")
    appointment = db.query(Appointment).join(
        Patient, Appointment.patient_id == Patient.id
    ).filter(
        Appointment.id == s.appointment_id,
        Appointment.deleted_at.is_(None),
        Patient.tenant_id == Appointment.tenant_id,
        Patient.deleted_at.is_(None),
        Patient.user.has(User.deleted_at.is_(None) & (User.tenant_id == Patient.tenant_id)),
    ).first()
    if not appointment or not appointment.patient or appointment.patient.deleted_at is not None:
        raise HTTPException(404, "Not found")
    if s.answered_at:
        raise HTTPException(409, "Already answered")
    s.nps_score = payload.nps_score
    s.comments = payload.comments
    s.answered_at = datetime.now(timezone.utc)
    log_phi(
        db, user_id=None, patient_id=appointment.patient_id, action="update",
        resource="survey_response", resource_id=s.id,
        tenant_id=appointment.tenant_id, request=request,
    )
    return {"detail": "Thanks"}


@router.get("/admin/aggregate",
            dependencies=[Depends(require_permission("reports", "read", "admin"))])
def aggregate(user: User = Depends(get_current_active_user),
              db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    ids = tenant_scope_ids(user, db)
    rows = db.query(SurveyResponse).join(
        Appointment, Appointment.id == SurveyResponse.appointment_id
    ).filter(
        SurveyResponse.nps_score.isnot(None),
        Appointment.tenant_id.in_(ids),
        Appointment.deleted_at.is_(None),
    ).all()
    if not rows:
        return {"responses": 0, "promoters": 0, "passives": 0, "detractors": 0, "nps": 0,
                "nps_score": 0, "total": 0, "avg_score": 0}
    promoters = sum(1 for r in rows if r.nps_score >= 9)
    detractors = sum(1 for r in rows if r.nps_score <= 6)
    passives = sum(1 for r in rows if 7 <= r.nps_score <= 8)
    n = len(rows)
    nps = round((promoters / n - detractors / n) * 100, 2)
    avg = round(sum(r.nps_score for r in rows) / n, 2)
    return {"responses": n, "promoters": promoters, "passives": passives,
            "detractors": detractors, "nps": nps,
            "nps_score": nps, "total": n, "avg_score": avg}
