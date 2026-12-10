from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserBase(BaseModel):
    email: EmailStr
    full_name: str
    phone: str | None = None
    role: str = "patient"


class UserCreate(UserBase):
    password: str = Field(min_length=8)


class UserUpdate(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    is_active: bool | None = None
    role: str | None = None
    clinic_role_id: int | None = None


class UserOut(UserBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    is_active: bool
    created_at: datetime
    clinic_role_id: int | None = None


class ClinicRolePermissionOut(BaseModel):
    resource: str
    can_read: bool
    can_write: bool
    can_delete: bool
    can_export: bool


class UserMeOut(UserOut):
    permissions: list[ClinicRolePermissionOut] = []
    clinic_role_name: str | None = None
