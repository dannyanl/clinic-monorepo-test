from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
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


@router.get("", response_model=list[ClinicServiceOut])
def list_services(
    include_inactive: bool = Query(False),
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant_id = _clinic_admin(me)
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
    return service
