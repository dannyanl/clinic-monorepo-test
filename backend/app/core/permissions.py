from enum import StrEnum


class Role(StrEnum):
    SUPERADMIN = "superadmin"
    ADMIN = "admin"
    DOCTOR = "doctor"
    RECEPTIONIST = "receptionist"
    PHARMACIST = "pharmacist"
    NURSE = "nurse"
    PATIENT = "patient"


STAFF_ROLES = {Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.NURSE, Role.PHARMACIST}
PLATFORM_ROLES = {Role.SUPERADMIN}
ALL_INTERNAL_ROLES = {Role.SUPERADMIN, Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.NURSE, Role.PHARMACIST}
