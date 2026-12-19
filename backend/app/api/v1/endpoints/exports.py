from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.phi_audit import log_phi_batch
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, Doctor, MedicalRecord, Patient, User
from app.services.export_service import to_csv, to_xlsx
from app.services.pdf_service import report_pdf

router = APIRouter(dependencies=[Depends(require_permission("reports", "export",
                                                           "admin", "receptionist"))])


def _appt_rows(
    db: Session,
    user: User,
    from_date: date | None,
    to_date: date | None,
    request: Request,
):
    block_superadmin_phi(user)
    if from_date and to_date:
        if from_date > to_date:
            raise HTTPException(400, "from_date must be on or before to_date")
        if (to_date - from_date).days > 366:
            raise HTTPException(400, "Export date range cannot exceed 366 days")
    ids = tenant_scope_ids(user, db)
    q = db.query(Appointment).options(
        joinedload(Appointment.doctor).joinedload(Doctor.user),
        joinedload(Appointment.patient).joinedload(Patient.user),
    ).filter(
        Appointment.tenant_id.in_(ids),
        Appointment.deleted_at.is_(None),
        Appointment.patient.has(
            Patient.deleted_at.is_(None) & (Patient.tenant_id == Appointment.tenant_id)
        ),
        Appointment.doctor.has(Doctor.tenant_id == Appointment.tenant_id),
    )
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(
            Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id
        ).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        q = q.filter(Appointment.doctor_id == doctor.id)
    if from_date:
        q = q.filter(
            Appointment.starts_at >= datetime.combine(from_date, time.min, tzinfo=timezone.utc)
        )
    if to_date:
        q = q.filter(
            Appointment.starts_at < datetime.combine(
                to_date + timedelta(days=1), time.min, tzinfo=timezone.utc,
            )
        )
    appointments = q.order_by(Appointment.starts_at).all()
    log_phi_batch(
        db,
        user_id=user.id,
        action="export",
        resource="appointment_export",
        request=request,
        accesses=[
            {"patient_id": appointment.patient_id,
             "tenant_id": appointment.tenant_id,
             "resource_id": appointment.id}
            for appointment in appointments
        ],
    )
    return [[
        a.id,
        a.doctor.user.full_name if a.doctor else "",
        a.patient.user.full_name if a.patient else "",
        a.starts_at.isoformat(),
        a.ends_at.isoformat(),
        a.status, a.reason or "",
    ] for a in appointments]


HEADERS_APPTS = ["ID", "Profesional", "Paciente", "Inicio", "Fin", "Estado", "Motivo"]


@router.get("/appointments.csv", dependencies=[Depends(require_permission("appointments", "export", "admin", "receptionist"))])
def appts_csv(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_active_user),
              from_date: date | None = None, to_date: date | None = None):
    data = to_csv(HEADERS_APPTS, _appt_rows(db, user, from_date, to_date, request))
    return Response(data, media_type="text/csv", headers={
        "Content-Disposition": 'attachment; filename="appointments.csv"',
        "Cache-Control": "no-store", "Pragma": "no-cache", "X-Content-Type-Options": "nosniff",
    })


@router.get("/appointments.xlsx", dependencies=[Depends(require_permission("appointments", "export", "admin", "receptionist"))])
def appts_xlsx(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_active_user),
               from_date: date | None = None, to_date: date | None = None):
    data = to_xlsx(HEADERS_APPTS, _appt_rows(db, user, from_date, to_date, request), "Turnos")
    return Response(data,
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="appointments.xlsx"',
                             "Cache-Control": "no-store", "Pragma": "no-cache",
                             "X-Content-Type-Options": "nosniff"})


@router.get("/appointments.pdf", dependencies=[Depends(require_permission("appointments", "export", "admin", "receptionist"))])
def appts_pdf(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_active_user),
              from_date: date | None = None, to_date: date | None = None):
    rows = [[str(c) for c in r] for r in _appt_rows(db, user, from_date, to_date, request)]
    data = report_pdf(title="Listado de turnos", headers=HEADERS_APPTS, rows=rows)
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="appointments.pdf"',
                             "Cache-Control": "no-store", "Pragma": "no-cache",
                             "X-Content-Type-Options": "nosniff"})


@router.get("/patients.csv", dependencies=[Depends(require_permission("patients", "export", "admin"))])
def patients_csv(request: Request, db: Session = Depends(get_db),
                 user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    ids = tenant_scope_ids(user, db)
    patient_query = (
        db.query(Patient)
        .options(joinedload(Patient.user))
        .filter(
            Patient.deleted_at.is_(None),
            Patient.tenant_id.in_(ids),
            Patient.user.has(User.deleted_at.is_(None) & (User.tenant_id == Patient.tenant_id)),
        )
    )
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(
            Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id
        ).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        record_patients = db.query(MedicalRecord.patient_id).filter(
            MedicalRecord.doctor_id == doctor.id
        )
        appointment_patients = db.query(Appointment.patient_id).filter(
            Appointment.doctor_id == doctor.id,
            Appointment.tenant_id == doctor.tenant_id,
            Appointment.deleted_at.is_(None),
        )
        patient_query = patient_query.filter(
            or_(Patient.id.in_(record_patients), Patient.id.in_(appointment_patients))
        )
    patients = patient_query.all()
    rows = [[
        patient.id,
        patient.user.full_name if patient.user else "",
        patient.user.email if patient.user else "",
        patient.dni or "",
        str(patient.birth_date) if patient.birth_date else "",
        patient.user.phone if patient.user else "",
    ] for patient in patients]
    log_phi_batch(
        db,
        user_id=user.id,
        action="export",
        resource="patient_export",
        request=request,
        accesses=[
            {"patient_id": patient.id, "tenant_id": patient.tenant_id}
            for patient in patients
        ],
    )
    data = to_csv(["ID", "Nombre", "Email", "DNI", "Nacimiento", "Tel"], rows)
    return Response(data, media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="patients.csv"',
                             "Cache-Control": "no-store", "Pragma": "no-cache",
                             "X-Content-Type-Options": "nosniff"})
