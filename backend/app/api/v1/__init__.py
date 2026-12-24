from fastapi import APIRouter

from .endpoints import (
    tenants, compliance, superadmin, superadmin_saas,
    auth, users, doctors, patients, specialties, appointments, reports, admin,
    locations, insurance, ehr, payments, files, waiting_list,
    two_factor, webhooks, search, exports, links, consents, waiting_room,
    inventory, prescriptions_pdf, surveys, calendar, templates, branding,
    trash, policies, prescription_verify,
    clinic_roles, tenant_networks, patient_documents, patient_clinics, staff, medical_certificates, support, inpatient,
    certificate_verify, billing, clinic_billing, fhir, clinic_services, clinical, surgical, emergency, laboratory, imaging, pathology, ai_assistant, pharmacy, pharmacy_operations, pharmacy_prescriptions, pharmacy_administration, pharmacy_pos, pharmacy_insights, patient_record_transfers, patient_transfer_attachments,
)

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(two_factor.router, prefix="/auth/2fa", tags=["auth"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(specialties.router, prefix="/specialties", tags=["specialties"])
api_router.include_router(locations.router, prefix="/locations", tags=["locations"])
api_router.include_router(doctors.router, prefix="/doctors", tags=["doctors"])
api_router.include_router(patients.router, prefix="/patients", tags=["patients"])
api_router.include_router(patient_clinics.router, prefix="/patients", tags=["patient-clinics"])
api_router.include_router(patient_record_transfers.router, prefix="/patient-record-transfers", tags=["patient-record-transfers"])\napi_router.include_router(patient_transfer_attachments.router, prefix="/patient-record-transfers", tags=["patient-record-transfer-attachments"])
api_router.include_router(appointments.router, prefix="/appointments", tags=["appointments"])
api_router.include_router(waiting_list.router, prefix="/waiting-list", tags=["waiting-list"])
api_router.include_router(waiting_room.router, prefix="/waiting-room", tags=["waiting-room"])
api_router.include_router(ehr.router, prefix="/medical-records", tags=["medical-records"])
api_router.include_router(prescriptions_pdf.router, prefix="/medical-records", tags=["medical-records"])
api_router.include_router(prescription_verify.router, prefix="/verify-prescription", tags=["public"])
api_router.include_router(medical_certificates.router, prefix="/certificates", tags=["certificates"])
api_router.include_router(certificate_verify.router, prefix="/verify-certificate", tags=["public"])
api_router.include_router(files.router, prefix="/files", tags=["files"])
api_router.include_router(insurance.router, prefix="/insurance", tags=["insurance"])
api_router.include_router(payments.router, prefix="/payments", tags=["payments"])
api_router.include_router(webhooks.router, prefix="/webhooks", tags=["webhooks"])
api_router.include_router(billing.router, prefix="/billing", tags=["billing"])
api_router.include_router(clinic_billing.router, prefix="/clinic-invoices", tags=["clinic-invoices"])
api_router.include_router(fhir.router, prefix="/integrations/fhir", tags=["fhir"])
api_router.include_router(reports.router, prefix="/reports", tags=["reports"])
api_router.include_router(tenants.router, prefix="/tenants", tags=["tenants"])
api_router.include_router(compliance.router, prefix="/compliance", tags=["compliance"])
api_router.include_router(admin.router, prefix="/admin", tags=["admin"])
api_router.include_router(search.router, prefix="/search", tags=["search"])
api_router.include_router(exports.router, prefix="/export", tags=["export"])
api_router.include_router(links.router, prefix="/links", tags=["public"])
api_router.include_router(consents.router, prefix="/consents", tags=["consents"])
api_router.include_router(inventory.router, prefix="/inventory", tags=["inventory"])
api_router.include_router(pharmacy.router, prefix="/pharmacy/catalog", tags=["pharmacy-catalog"])
api_router.include_router(pharmacy_operations.router, prefix="/pharmacy/operations", tags=["pharmacy-operations"])
api_router.include_router(pharmacy_prescriptions.router, prefix="/pharmacy", tags=["pharmacy-prescriptions"])
api_router.include_router(pharmacy_administration.router, prefix="/pharmacy", tags=["pharmacy-medication-administration"])
api_router.include_router(pharmacy_pos.router, prefix="/pharmacy/pos", tags=["pharmacy-pos"])
api_router.include_router(pharmacy_insights.router, prefix="/pharmacy/insights", tags=["pharmacy-insights"])
api_router.include_router(surveys.router, prefix="/surveys", tags=["surveys"])
api_router.include_router(calendar.router, prefix="/calendar", tags=["calendar"])
api_router.include_router(templates.router, prefix="/templates", tags=["admin"])
api_router.include_router(branding.router, prefix="/branding", tags=["branding"])
api_router.include_router(trash.router, prefix="/trash", tags=["admin"])
api_router.include_router(policies.router, prefix="/policies", tags=["admin"])
api_router.include_router(superadmin.router, prefix="/superadmin", tags=["superadmin"])
api_router.include_router(superadmin_saas.router, prefix="/superadmin/saas", tags=["superadmin-saas"])
# v6 routes
api_router.include_router(clinic_roles.router, prefix="/clinic-roles", tags=["clinic-roles"])
api_router.include_router(tenant_networks.router, prefix="/clinics", tags=["clinics"])
api_router.include_router(patient_documents.router, prefix="/patient-documents", tags=["patient-documents"])
api_router.include_router(staff.router, prefix="/staff", tags=["staff"])
api_router.include_router(clinic_services.router, prefix="/clinic-services", tags=["clinic-services"])
api_router.include_router(support.router, prefix="/support", tags=["support"])

api_router.include_router(clinical.router, prefix="/encounters", tags=["clinical-encounters"])
api_router.include_router(surgical.router, prefix="/surgical-cases", tags=["surgical-workflow"])

api_router.include_router(inpatient.router, prefix="/inpatient", tags=["inpatient-workflow"])
api_router.include_router(emergency.router, prefix="/emergency", tags=["emergency-workflow"])
api_router.include_router(laboratory.router, prefix="/laboratory", tags=["laboratory-workflow"])
api_router.include_router(imaging.router, prefix="/imaging", tags=["imaging-workflow"])
api_router.include_router(pathology.router, prefix="/pathology", tags=["pathology-workflow"])
api_router.include_router(ai_assistant.router, prefix="/ai-assistant", tags=["ai-assistant"])
