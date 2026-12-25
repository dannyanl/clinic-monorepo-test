"""Clinic network management — group multiple clinics/tenants under one brand."""
import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.core.permissions import Role
from app.core.tenant_guard import block_superadmin_phi
from app.database.database import get_db
from app.models import Patient, PatientClinicMembership, RefreshToken, Tenant, TenantNetwork, User


def _revoke_network_patient_memberships(db: Session, tenant_id: int) -> None:
    """Remove only links derived from the network the clinic is leaving."""
    from datetime import datetime, timezone

    tenant = db.get(Tenant, tenant_id)
    old_network_id = tenant.network_id if tenant else None
    old_network_tenant_ids = {
        row[0] for row in db.query(Tenant.id).filter(
            Tenant.network_id == old_network_id,
            Tenant.status == "active",
        ).all()
    } if old_network_id is not None else {tenant_id}
    target_links = db.query(PatientClinicMembership).filter(
        PatientClinicMembership.tenant_id == tenant_id,
        PatientClinicMembership.status == "active",
    ).with_for_update().all()
    patient_ids = {row.patient_id for row in target_links}
    home_or_opt_in_ids = {
        row.patient_id for row in target_links
        if row.source in {"home", "patient_opt_in"}
    }
    now = datetime.now(timezone.utc)

    for patient_id in patient_ids:
        query = db.query(PatientClinicMembership).filter(
            PatientClinicMembership.patient_id == patient_id,
            PatientClinicMembership.status == "active",
            PatientClinicMembership.source == "network",
        ).with_for_update()
        if patient_id in home_or_opt_in_ids:
            # This patient is attached to the clinic leaving the network as
            # their home clinic or by explicit opt-in. Revoke all sibling
            # links derived from the old network, but retain their selected
            # clinic membership.
            query = query.filter(
                PatientClinicMembership.tenant_id.in_(old_network_tenant_ids),
                PatientClinicMembership.tenant_id != tenant_id,
            )
        else:
            # This patient belongs to another clinic in the old network;
            # revoke only the membership in the clinic being moved.
            query = query.filter(PatientClinicMembership.tenant_id == tenant_id)

        revoked_tenant_ids = set()
        for membership in query.all():
            membership.status = "revoked"
            membership.revoked_at = now
            revoked_tenant_ids.add(membership.tenant_id)

        patient = db.get(Patient, patient_id)
        if not patient or not patient.user:
            continue
        active_tenant_id = patient.user.active_tenant_id or patient.user.tenant_id
        if active_tenant_id not in revoked_tenant_ids:
            continue
        fallback = db.query(PatientClinicMembership).join(
            Tenant, Tenant.id == PatientClinicMembership.tenant_id
        ).filter(
            PatientClinicMembership.patient_id == patient_id,
            PatientClinicMembership.status == "active",
            PatientClinicMembership.tenant_id.notin_(revoked_tenant_ids),
            Tenant.status == "active",
        ).order_by(
            PatientClinicMembership.is_primary.desc(),
            PatientClinicMembership.created_at.asc(),
        ).first()
        patient.user.active_tenant_id = fallback.tenant_id if fallback else None
        if not fallback and patient.tenant_id in revoked_tenant_ids:
            patient.user.tenant_id = None
        patient.user.token_version = (patient.user.token_version or 0) + 1
        db.query(RefreshToken).filter(
            RefreshToken.user_id == patient.user.id,
            RefreshToken.revoked.is_(False),
        ).update({"revoked": True}, synchronize_session=False)


def _sync_network_patient_memberships(db: Session, network_id: int) -> None:
    """Make basic identity memberships symmetric across active network clinics."""
    clinic_ids = [
        row[0] for row in db.query(Tenant.id).filter(
            Tenant.network_id == network_id,
            Tenant.status == "active",
        ).all()
    ]
    if not clinic_ids:
        return
    patient_ids = {
        row[0] for row in db.query(PatientClinicMembership.patient_id).filter(
            PatientClinicMembership.tenant_id.in_(clinic_ids),
            PatientClinicMembership.status == "active",
        ).distinct().all()
    }
    for patient_id in patient_ids:
        patient = db.get(Patient, patient_id)
        if not patient or patient.deleted_at is not None:
            continue
        existing_rows = db.query(PatientClinicMembership).filter(
            PatientClinicMembership.patient_id == patient_id,
            PatientClinicMembership.tenant_id.in_(clinic_ids),
        ).with_for_update().all()
        by_tenant = {row.tenant_id: row for row in existing_rows}
        for clinic_id in clinic_ids:
            membership = by_tenant.get(clinic_id)
            if membership and membership.status == "active":
                continue
            source = "home" if patient.tenant_id == clinic_id else "network"
            if membership:
                membership.status = "active"
                membership.revoked_at = None
                if membership.source == "network" or patient.tenant_id == clinic_id:
                    membership.source = source
            else:
                db.add(PatientClinicMembership(
                    patient_id=patient_id,
                    tenant_id=clinic_id,
                    status="active",
                    source=source,
                    is_primary=(patient.tenant_id == clinic_id),
                ))


router = APIRouter()


class NetworkIn(BaseModel):
    name: str
    description: Optional[str] = None
    owner_email: Optional[str] = None


class NetworkOut(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    owner_email: Optional[str] = None
    tenant_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class TenantLocationOut(BaseModel):
    id: int
    name: str
    slug: str
    address_line: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    phone: Optional[str] = None
    status: str
    distance_km: Optional[float] = None

    model_config = ConfigDict(from_attributes=True)


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _tenant_to_location(t: Tenant, dist: float | None = None) -> TenantLocationOut:
    return TenantLocationOut(
        id=t.id, name=t.name, slug=t.slug,
        address_line=getattr(t, "address_line", None),
        city=getattr(t, "city", None),
        country=getattr(t, "country", None),
        latitude=getattr(t, "latitude", None),
        longitude=getattr(t, "longitude", None),
        phone=getattr(t, "phone", None),
        status=t.status,
        distance_km=round(dist, 2) if dist is not None else None,
    )


# ── Public / patient-facing endpoints ─────────────────────────────────────────

@router.get("/nearby", response_model=list[TenantLocationOut])
def nearby_clinics(
    lat: float = Query(..., description="User latitude"),
    lng: float = Query(..., description="User longitude"),
    radius_km: float = Query(50.0, description="Search radius in km"),
    db: Session = Depends(get_db),
):
    """Return active clinics sorted by distance from the given coordinates."""
    tenants = (
        db.query(Tenant)
        .filter(Tenant.status == "active", Tenant.latitude.isnot(None), Tenant.longitude.isnot(None))
        .all()
    )
    results = []
    for t in tenants:
        dist = _haversine(lat, lng, t.latitude, t.longitude)
        if dist <= radius_km:
            results.append(_tenant_to_location(t, dist))
    results.sort(key=lambda x: x.distance_km or 0)
    return results


@router.get("/all-clinics", response_model=list[TenantLocationOut])
def all_clinics(db: Session = Depends(get_db)):
    """Return all active clinics (for patient signup dropdown)."""
    tenants = db.query(Tenant).filter(Tenant.status == "active").order_by(Tenant.name).all()
    return [_tenant_to_location(t) for t in tenants]


# ── Admin: view their own clinic network ──────────────────────────────────────

@router.get("/my-network", response_model=list[TenantLocationOut],
            dependencies=[Depends(require_permission("admin", "read", Role.ADMIN))])
def my_network(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    """Return all clinics in the same network as the current admin's clinic."""
    block_superadmin_phi(me)
    my_tenant = db.get(Tenant, me.tenant_id)
    if not my_tenant:
        raise HTTPException(404, "Clinic not found")

    if my_tenant.network_id:
        # Admin is part of a network — show all network members
        clinics = (
            db.query(Tenant)
            .filter(Tenant.network_id == my_tenant.network_id, Tenant.status == "active")
            .order_by(Tenant.name)
            .all()
        )
    else:
        # No network yet — just show their own clinic
        clinics = [my_tenant]

    return [_tenant_to_location(t) for t in clinics]


# ── Superadmin network management ─────────────────────────────────────────────

@router.get("/networks", response_model=list[NetworkOut],
            dependencies=[Depends(require_permission("admin", "read", Role.SUPERADMIN))])
def list_networks(db: Session = Depends(get_db)):
    networks = db.query(TenantNetwork).order_by(TenantNetwork.name).all()
    out = []
    for n in networks:
        count = db.query(Tenant).filter(Tenant.network_id == n.id).count()
        out.append(NetworkOut(
            id=n.id, name=n.name, description=n.description,
            owner_email=n.owner_email, tenant_count=count,
        ))
    return out


@router.post("/networks", response_model=NetworkOut, status_code=201,
             dependencies=[Depends(require_permission("admin", "write", Role.SUPERADMIN))])
def create_network(payload: NetworkIn, request: Request,
                   db: Session = Depends(get_db),
                   user: User = Depends(get_current_active_user)):
    net = TenantNetwork(**payload.model_dump())
    db.add(net)
    db.commit()
    db.refresh(net)
    log_activity(db, user_id=user.id, action="network.create",
                 entity="tenant_network", entity_id=net.id, request=request)
    return NetworkOut(id=net.id, name=net.name, description=net.description,
                      owner_email=net.owner_email, tenant_count=0)


@router.patch("/networks/{nid}", response_model=NetworkOut,
              dependencies=[Depends(require_permission("admin", "write", Role.SUPERADMIN))])
def update_network(nid: int, payload: NetworkIn, request: Request,
                   db: Session = Depends(get_db),
                   user: User = Depends(get_current_active_user)):
    net = db.get(TenantNetwork, nid)
    if not net:
        raise HTTPException(404, "Network not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(net, k, v)
    db.commit()
    db.refresh(net)
    count = db.query(Tenant).filter(Tenant.network_id == net.id).count()
    log_activity(db, user_id=user.id, action="network.update",
                 entity="tenant_network", entity_id=net.id, request=request)
    return NetworkOut(id=net.id, name=net.name, description=net.description,
                      owner_email=net.owner_email, tenant_count=count)


@router.post("/networks/{nid}/assign/{tid}",
             dependencies=[Depends(require_permission("admin", "write", Role.SUPERADMIN))])
def assign_to_network(nid: int, tid: int, request: Request,
                      db: Session = Depends(get_db),
                      user: User = Depends(get_current_active_user)):
    net = db.get(TenantNetwork, nid)
    if not net:
        raise HTTPException(404, "Network not found")
    tenant = db.get(Tenant, tid)
    if not tenant:
        raise HTTPException(404, "Tenant not found")
    # Remove only memberships that existed solely because of the previous
    # network assignment. Home and patient-opt-in links remain intact.
    _revoke_network_patient_memberships(db, tenant.id)
    tenant.network_id = nid
    db.flush()
    _sync_network_patient_memberships(db, nid)
    db.commit()
    log_activity(db, user_id=user.id, action="network.assign_tenant",
                 entity="tenant", entity_id=tid,
                 metadata={"network_id": nid}, request=request)
    return {"detail": f"Tenant {tid} assigned to network {nid}"}


@router.delete("/networks/{nid}/tenants/{tid}", status_code=204,
               dependencies=[Depends(require_permission("admin", "delete", Role.SUPERADMIN))])
def remove_from_network(nid: int, tid: int, request: Request,
                        db: Session = Depends(get_db),
                        user: User = Depends(get_current_active_user)):
    tenant = db.query(Tenant).filter(Tenant.id == tid, Tenant.network_id == nid).first()
    if not tenant:
        raise HTTPException(404, "Tenant not found in this network")
    _revoke_network_patient_memberships(db, tenant.id)
    tenant.network_id = None
    db.commit()
    log_activity(db, user_id=user.id, action="network.remove_tenant",
                 entity="tenant", entity_id=tid,
                 metadata={"network_id": nid}, request=request)
