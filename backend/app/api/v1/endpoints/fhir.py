from datetime import date, timezone
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session, joinedload
from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.phi_audit import log_phi_batch
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, Doctor, MedicalRecord, Patient, User

router = APIRouter()

def _full_url(resource_type: str, resource_id: int | str) -> str:
    stable_id = uuid.uuid5(uuid.NAMESPACE_URL, f"clinix-fhir:{resource_type}:{resource_id}")
    return f"urn:uuid:{stable_id}"

def _iso(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat().replace("+00:00", "Z")

def _patient_resource(patient):
    resource = {"resourceType": "Patient", "id": str(patient.id), "active": patient.deleted_at is None,
                "name": [{"text": patient.user.full_name}]}
    if patient.birth_date:
        resource["birthDate"] = patient.birth_date.isoformat()
    if patient.phone_e164:
        resource["telecom"] = [{"system": "phone", "value": patient.phone_e164}]
    if patient.country_code:
        resource["address"] = [{"country": patient.country_code}]
    if patient.blood_type:
        resource["extension"] = [{"url": "http://hl7.org/fhir/StructureDefinition/patient-bloodGroup",
                                  "valueString": patient.blood_type}]
    return resource

def _doctor_resource(doctor):
    return {"resourceType": "Practitioner", "id": str(doctor.id), "active": True,
            "name": [{"text": doctor.user.full_name}],
            "identifier": [{"system": "urn:clinix:medical-license", "value": doctor.license_number}]}

def _observation(record, code, display, value, unit, unit_code):
    return {"resourceType": "Observation", "id": f"{record.id}-{code.lower()}",
            "status": "final",
            "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                      "code": "vital-signs"}]}],
            "code": {"coding": [{"system": "http://loinc.org", "code": code, "display": display}]},
            "subject": {"reference": _full_url("Patient", record.patient_id)},
            "effectiveDateTime": _iso(record.created_at),
            "valueQuantity": {"value": value, "unit": unit,
                              "system": "http://unitsofmeasure.org", "code": unit_code}}

@router.get("/metadata")
def fhir_metadata():
    return {"resourceType": "CapabilityStatement", "status": "active", "kind": "instance",
            "date": date.today().isoformat(), "fhirVersion": "4.0.1", "format": ["json"],
            "implementation": {"description": "FHIR R4 patient-scoped Bundle export; resource reads and writes are not exposed."}}

@router.get("/Bundle", dependencies=[Depends(require_permission("medical_records", "export", "admin", "doctor", "patient"))])
def export_fhir_bundle(request: Request, patient_id: int,
                       user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    patient = db.query(Patient).options(joinedload(Patient.user)).filter(
        Patient.id == patient_id, Patient.tenant_id.in_(tenant_scope_ids(user, db)),
        Patient.deleted_at.is_(None),
        Patient.user.has(User.deleted_at.is_(None) & (User.tenant_id == Patient.tenant_id)),
    ).first()
    if not patient:
        raise HTTPException(404, "Patient not found")
    if user.role == "patient" and patient.user_id != user.id:
        raise HTTPException(403, "Access denied")
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == patient.tenant_id).first()
        assigned = db.query(Appointment.id).filter(
            Appointment.patient_id == patient.id,
            Appointment.doctor_id == (doctor.id if doctor else -1),
            Appointment.tenant_id == patient.tenant_id, Appointment.deleted_at.is_(None),
        ).first()
        if not assigned:
            raise HTTPException(403, "Patient is not assigned to this doctor")
    records = db.query(MedicalRecord).options(
        joinedload(MedicalRecord.doctor).joinedload(Doctor.user),
        joinedload(MedicalRecord.prescriptions)
    ).filter(
        MedicalRecord.patient_id == patient.id,
        MedicalRecord.doctor.has(Doctor.tenant_id == patient.tenant_id),
    ).order_by(MedicalRecord.created_at.asc()).all()
    appointments = db.query(Appointment).options(
        joinedload(Appointment.doctor).joinedload(Doctor.user)
    ).filter(Appointment.patient_id == patient.id, Appointment.tenant_id == patient.tenant_id,
             Appointment.deleted_at.is_(None)).order_by(Appointment.starts_at.asc()).all()
    entries = [{"fullUrl": _full_url("Patient", patient.id), "resource": _patient_resource(patient)}]
    seen = set()
    status_map = {"pending":"proposed","confirmed":"booked","cancelled":"cancelled",
                  "completed":"fulfilled","no_show":"noshow","checked_in":"arrived"}
    for appt in appointments:
        doctor = appt.doctor
        if doctor.id not in seen:
            entries.append({"fullUrl": _full_url("Practitioner", doctor.id), "resource": _doctor_resource(doctor)})
            seen.add(doctor.id)
        entries.append({"fullUrl": _full_url("Appointment", appt.id), "resource": {
            "resourceType": "Appointment", "id": str(appt.id),
            "status": status_map.get(appt.status, "proposed"), "start": _iso(appt.starts_at),
            "end": _iso(appt.ends_at), "participant": [
                {"actor": {"reference": _full_url("Patient", patient.id)}, "status": "accepted"},
                {"actor": {"reference": _full_url("Practitioner", doctor.id)}, "status": "accepted"}]}})
    for record in records:
        if record.doctor_id not in seen:
            entries.append({"fullUrl": _full_url("Practitioner", record.doctor_id), "resource": _doctor_resource(record.doctor)})
            seen.add(record.doctor_id)
        entries.append({"fullUrl": _full_url("Encounter", record.id), "resource": {
            "resourceType": "Encounter", "id": str(record.id), "status": "finished",
            "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                      "code": "AMB", "display": "ambulatory"},
            "subject": {"reference": _full_url("Patient", patient.id)},
            "participant": [{"individual": {"reference": _full_url("Practitioner", record.doctor_id)}}],
            "period": {"start": _iso(record.created_at)},
            "reasonCode": [{"text": record.chief_complaint}] if record.chief_complaint else []}})
        if record.diagnosis or record.icd10_code or record.icd11_code:
            coding = []
            if record.icd10_code:
                coding.append({"system": "http://hl7.org/fhir/sid/icd-10", "code": record.icd10_code})
            if record.icd11_code:
                coding.append({"system": "http://id.who.int/icd/release/11/mms", "code": record.icd11_code})
            entries.append({"fullUrl": _full_url("Condition", record.id), "resource": {
                "resourceType": "Condition", "id": str(record.id),
                "clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                                                "code": "unknown"}]},
                "code": {"coding": coding, "text": record.diagnosis},
                "subject": {"reference": _full_url("Patient", patient.id)},
                "encounter": {"reference": _full_url("Encounter", record.id)},
                "recordedDate": _iso(record.created_at)}})
        for prescription in record.prescriptions:
            dosage = "; ".join(part for part in [
                prescription.dosage, prescription.frequency, prescription.duration,
                prescription.instructions,
            ] if part)
            entries.append({"fullUrl": _full_url("MedicationRequest", prescription.id), "resource": {
                "resourceType": "MedicationRequest", "id": str(prescription.id),
                "status": "unknown", "intent": "order",
                "medicationCodeableConcept": {"text": prescription.drug},
                "subject": {"reference": _full_url("Patient", patient.id)},
                "encounter": {"reference": _full_url("Encounter", record.id)},
                "authoredOn": _iso(prescription.created_at),
                "dosageInstruction": [{"text": dosage}] if dosage else []}})
        vitals = [
            ("8480-6","Systolic blood pressure",record.systolic_bp_mm_hg,"mmHg","mm[Hg]"),
            ("8462-4","Diastolic blood pressure",record.diastolic_bp_mm_hg,"mmHg","mm[Hg]"),
            ("8867-4","Heart rate",record.heart_rate_bpm,"/min","/min"),
            ("9279-1","Respiratory rate",record.respiratory_rate_min,"/min","/min"),
            ("8310-5","Body temperature",record.temperature_celsius,"Cel","Cel"),
            ("59408-5","Oxygen saturation",record.oxygen_saturation_pct,"%","%"),
            ("29463-7","Body weight",record.weight_kg,"kg","kg"),
            ("8302-2","Body height",record.height_cm,"cm","cm")]
        for code, display, value, unit, unit_code in vitals:
            if value is not None:
                entries.append({"fullUrl": _full_url("Observation", f"{record.id}-{code}"),
                                "resource": _observation(record, code, display, value, unit, unit_code)})
    log_phi_batch(db, user_id=user.id, action="export", resource="fhir_bundle", request=request,
                  accesses=[{"patient_id": patient.id, "tenant_id": patient.tenant_id, "resource_id": r.id}
                            for r in records] or [{"patient_id": patient.id, "tenant_id": patient.tenant_id,
                                                  "resource_id": patient.id}])
    return {"resourceType": "Bundle", "type": "collection", "total": len(entries), "entry": entries}
