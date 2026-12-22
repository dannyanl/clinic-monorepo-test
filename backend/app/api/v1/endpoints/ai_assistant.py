from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.config.settings import settings
from app.core.phi_audit import log_phi
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import ClinicalEncounter, Doctor, User
from app.schemas.ai_assistant import AIDraftRequest
from app.services.ai_assistant_service import create_supervised_draft

router = APIRouter()
ALLOWED = ("admin", "doctor", "nurse", "receptionist")


@router.get("/status", dependencies=[Depends(require_permission("medical_records", "read", *ALLOWED))])
def assistant_status(user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    return {
        "enabled": bool(settings.AI_ENABLED),
        "provider_configured": bool(settings.AI_API_BASE_URL and settings.AI_API_KEY and settings.AI_MODEL),
        "clinical_phi_allowed": bool(settings.AI_ALLOW_PHI),
        "model": settings.AI_MODEL if settings.AI_ENABLED else None,
        "human_review_required": True,
        "persists_prompts_or_outputs": False,
    }


@router.post("/draft", dependencies=[Depends(require_permission("medical_records", "read", *ALLOWED))])
async def create_draft(payload: AIDraftRequest, request: Request, db: Session = Depends(get_db),
                       user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    if payload.task == "clinical_summary":
        if user.role not in {"admin", "doctor", "nurse"}:
            raise HTTPException(403, "Clinical summaries require a clinical role")
        if not settings.AI_ALLOW_PHI:
            raise HTTPException(403, "Clinical AI processing is disabled until the clinic approves PHI processing")
        if not payload.encounter_id:
            raise HTTPException(422, "A clinical encounter is required for a clinical summary")
        encounter = db.query(ClinicalEncounter).filter(
            ClinicalEncounter.id == payload.encounter_id,
            ClinicalEncounter.tenant_id.in_(tenant_scope_ids(user, db)),
        ).first()
        if not encounter:
            raise HTTPException(404, "Clinical encounter not found")
        if user.role == "doctor":
            doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id).first()
            if not doctor or encounter.doctor_id != doctor.id:
                raise HTTPException(403, "Doctors may only summarize their own encounters")
        log_phi(db, user_id=user.id, patient_id=encounter.patient_id, action="ai_draft",
                resource="clinical_encounter", resource_id=encounter.id,
                tenant_id=encounter.tenant_id, request=request)
    else:
        if user.role not in {"admin", "receptionist"}:
            raise HTTPException(403, "Administrative AI tasks require an administrative role")
        if not payload.no_phi_confirmed:
            raise HTTPException(422, "Confirm that administrative input contains no patient-identifiable information")

    draft = await create_supervised_draft(task=payload.task, source_text=payload.source_text,
                                          instructions=payload.instructions)
    return {"draft": draft, "task": payload.task, "requires_human_review": True,
            "saved_to_record": False, "provider_model": settings.AI_MODEL}
