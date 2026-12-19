from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.audit import log_activity
from app.core.tenant_guard import block_superadmin_phi
from app.database.database import get_db
from app.models import ClinicService, User
from app.schemas import ClinicServiceCreate, ClinicServiceOut, ClinicServiceUpdate

router = APIRouter()


def _clinic_admin(user: User) -> int:
    block_superadmin_phi(user)
    if user.role != Role.ADMIN or not user.tenant_id:
        raise HTTPException(403, "Clinic administrator required")
    return user.tenant_id



@router.get(
    "/booking-options",
    dependencies=[Depends(require_permission("appointments", "read", Role.ADMIN, Role.RECEPTIONIST, Role.DOCTOR, Role.PATIENT))],
)
def booking_service_options(
    request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    """Return only active catalog items for the authenticated clinic's booking flow."""
    block_superadmin_phi(me)
    if not me.tenant_id or me.role not in {Role.ADMIN, Role.RECEPTIONIST, Role.DOCTOR, Role.PATIENT}:
        raise HTTPException(403, "Clinic booking access required")
    tenant_id = getattr(request.state, "tenant_id", None) or me.tenant_id
    if tenant_id != me.tenant_id:
        raise HTTPException(403, "No active clinic context")
    rows = db.query(ClinicService).filter(
        ClinicService.tenant_id == tenant_id,
        ClinicService.is_active.is_(True),
    ).order_by(ClinicService.category, ClinicService.name).all()
    return [
        {
            "id": row.id,
            "name": row.name,
            "description": row.description,
            "category": row.category,
            "duration_minutes": row.duration_minutes,
            "price": row.price,
            "currency": row.currency,
        }
        for row in rows
    ]

@router.get(
    "",
    response_model=list[ClinicServiceOut],
    dependencies=[Depends(require_permission("payments", "read", Role.ADMIN, Role.RECEPTIONIST))],
)
def list_services(
    request: Request,
    include_inactive: bool = Query(False),
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    block_superadmin_phi(me)
    if me.role not in {Role.ADMIN, Role.RECEPTIONIST} or not me.tenant_id:
        raise HTTPException(403, "Clinic billing access required")
    if include_inactive and me.role != Role.ADMIN:
        raise HTTPException(403, "Only clinic administrators can view archived services")
    tenant_id = getattr(request.state, "tenant_id", None) or me.tenant_id
    if tenant_id is None or tenant_id != me.tenant_id:
        raise HTTPException(403, "No active clinic context")
    query = db.query(ClinicService).filter(ClinicService.tenant_id == tenant_id)
    if not include_inactive:
        query = query.filter(ClinicService.is_active.is_(True))
    return query.order_by(ClinicService.category, ClinicService.name).all()


@router.post("", response_model=ClinicServiceOut, status_code=201,
             dependencies=[Depends(require_permission("admin", "write", Role.ADMIN))])
def create_service(
    payload: ClinicServiceCreate, request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant_id = _clinic_admin(me)
    name = payload.name.strip()
    duplicate = db.query(ClinicService.id).filter(
        ClinicService.tenant_id == tenant_id,
        ClinicService.name.ilike(name),
    ).first()
    if duplicate:
        raise HTTPException(409, "A service with this name already exists")
    service = ClinicService(tenant_id=tenant_id, **payload.model_dump(exclude={"name"}), name=name)
    db.add(service)
    db.commit()
    db.refresh(service)
    log_activity(db, user_id=me.id, action="clinic_service.create", entity="clinic_service", entity_id=service.id, request=request, metadata={"category": service.category, "currency": service.currency})
    return service


@router.patch("/{service_id}", response_model=ClinicServiceOut,
              dependencies=[Depends(require_permission("admin", "write", Role.ADMIN))])
def update_service(
    service_id: int, payload: ClinicServiceUpdate, request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant_id = _clinic_admin(me)
    service = db.query(ClinicService).filter(
        ClinicService.id == service_id,
        ClinicService.tenant_id == tenant_id,
    ).with_for_update().first()
    if not service:
        raise HTTPException(404, "Service not found")
    changes = payload.model_dump(exclude_unset=True)
    for required_field in ("name", "category", "duration_minutes", "price", "currency", "is_active"):
        if required_field in changes and changes[required_field] is None:
            raise HTTPException(422, f"{required_field} cannot be null")
    if "name" in changes and changes["name"] is not None:
        changes["name"] = changes["name"].strip()
        duplicate = db.query(ClinicService.id).filter(
            ClinicService.tenant_id == tenant_id,
            ClinicService.name.ilike(changes["name"]),
            ClinicService.id != service_id,
        ).first()
        if duplicate:
            raise HTTPException(409, "A service with this name already exists")
    if "currency" in changes and changes["currency"] is not None:
        changes["currency"] = changes["currency"].strip().upper()
    for key, value in changes.items():
        setattr(service, key, value)
    db.commit()
    db.refresh(service)
    log_activity(db, user_id=me.id, action="clinic_service.update", entity="clinic_service", entity_id=service.id, request=request, metadata={"changed_fields": sorted(changes.keys())})
    return service


@router.delete("/{service_id}", response_model=ClinicServiceOut,
               dependencies=[Depends(require_permission("admin", "write", Role.ADMIN))])
def archive_service(
    service_id: int,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant_id = _clinic_admin(me)
    service = db.query(ClinicService).filter(
        ClinicService.id == service_id,
        ClinicService.tenant_id == tenant_id,
    ).first()
    if not service:
        raise HTTPException(404, "Service not found")
    service.is_active = False
    db.commit()
    db.refresh(service)
    log_activity(db, user_id=me.id, action="clinic_service.archive", entity="clinic_service", entity_id=service.id)
    return service
