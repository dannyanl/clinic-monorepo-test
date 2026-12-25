from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import Patient, PatientClinicMembership, Tenant


def ensure_patient_clinic_memberships(db: Session, patient: Patient, home_tenant: Tenant) -> None:
    """Create home and same-network memberships; never shares clinical records."""
    tenant_query = db.query(Tenant).filter(Tenant.id == home_tenant.id, Tenant.status == "active")
    if home_tenant.network_id is not None:
        tenant_query = db.query(Tenant).filter(
            Tenant.status == "active",
            or_(Tenant.id == home_tenant.id, Tenant.network_id == home_tenant.network_id),
        )
    tenants = tenant_query.all()
    existing = {
        row.tenant_id: row
        for row in db.query(PatientClinicMembership).filter(
            PatientClinicMembership.patient_id == patient.id
        ).all()
    }
    for tenant in tenants:
        membership = existing.get(tenant.id)
        if membership and membership.status == "active":
            continue
        if membership:
            membership.status = "active"
            membership.revoked_at = None
            membership.source = "home" if tenant.id == home_tenant.id else "network"
        else:
            db.add(PatientClinicMembership(
                patient_id=patient.id,
                tenant_id=tenant.id,
                status="active",
                source="home" if tenant.id == home_tenant.id else "network",
                is_primary=(tenant.id == home_tenant.id),
            ))
