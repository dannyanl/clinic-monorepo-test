from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Location, User
from app.schemas import LocationCreate, LocationOut, LocationUpdate

router = APIRouter()


def _location_query(db: Session, user: User):
    block_superadmin_phi(user)
    scope = tenant_scope_ids(user, db)
    if not scope:
        return db.query(Location).filter(Location.id == -1)
    # Legacy locations with no safely inferred owner are intentionally invisible.
    return db.query(Location).filter(Location.tenant_id.in_(scope))


@router.get("", response_model=list[LocationOut])
def list_locations(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    return _location_query(db, me).order_by(Location.name).all()


@router.post(
    "", response_model=LocationOut, status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("admin", "write", Role.ADMIN))],
)
def create_location(
    payload: LocationCreate,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    block_superadmin_phi(me)
    if not me.tenant_id:
        raise HTTPException(403, "An active clinic is required")
    exists = db.query(Location.id).filter(
        Location.tenant_id == me.tenant_id,
        Location.name == payload.name,
    ).first()
    if exists:
        raise HTTPException(409, "Location already exists in this clinic")
    obj = Location(tenant_id=me.tenant_id, **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.patch(
    "/{loc_id}", response_model=LocationOut,
    dependencies=[Depends(require_permission("admin", "write", Role.ADMIN))],
)
def update_location(
    loc_id: int,
    payload: LocationUpdate,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    obj = _location_query(db, me).filter(Location.id == loc_id).first()
    if not obj:
        raise HTTPException(404, "Location not found")
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and db.query(Location.id).filter(
        Location.tenant_id == obj.tenant_id,
        Location.name == data["name"],
        Location.id != obj.id,
    ).first():
        raise HTTPException(409, "Location already exists in this clinic")
    for key, value in data.items():
        setattr(obj, key, value)
    db.commit()
    db.refresh(obj)
    return obj


@router.delete(
    "/{loc_id}", status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("admin", "delete", Role.ADMIN))],
)
def delete_location(
    loc_id: int,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    obj = _location_query(db, me).filter(Location.id == loc_id).first()
    if not obj:
        raise HTTPException(404, "Location not found")
    # A location referenced by schedules, doctors or appointments must not be
    # physically deleted. Preserve historical links and prevent FK failures.
    from app.models import Appointment, Doctor, Schedule
    in_use = (
        db.query(Doctor.id).filter(Doctor.location_id == loc_id).first()
        or db.query(Schedule.id).filter(Schedule.location_id == loc_id).first()
        or db.query(Appointment.id).filter(Appointment.location_id == loc_id).first()
    )
    if in_use:
        raise HTTPException(409, "Location is in use; move its schedules and appointments first")
    db.delete(obj)
    db.commit()
