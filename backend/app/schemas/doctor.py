from decimal import Decimal
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from .specialty import SpecialtyOut


class DoctorBase(BaseModel):
    specialty_id: int
    license_number: str
    bio: str | None = None
    consultation_fee: Decimal = Decimal("0")
    accepts_telemedicine: bool = False


class DoctorCreate(DoctorBase):
    email: EmailStr
    full_name: str
    phone: str | None = None
    password: str = Field(min_length=8)


class DoctorUpdate(BaseModel):
    specialty_id: int | None = None
    bio: str | None = None
    consultation_fee: Decimal | None = None
    accepts_telemedicine: bool | None = None
    full_name: str | None = None
    phone: str | None = None
    is_active: bool | None = None


class DoctorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    license_number: str
    bio: str | None = None
    consultation_fee: Decimal
    accepts_telemedicine: bool
    full_name: str
    email: EmailStr
    phone: str | None = None
    specialty: SpecialtyOut


class DoctorDirectoryOut(BaseModel):
    """Minimum information needed to discover a doctor without exposing contact or license data."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    full_name: str
    bio: str | None = None
    consultation_fee: Decimal
    accepts_telemedicine: bool
    specialty: SpecialtyOut
    # Private contact and professional identifiers are present only for clinic admins
    # (and the doctor's own profile endpoint).
    email: EmailStr | None = None
    phone: str | None = None
    license_number: str | None = None
