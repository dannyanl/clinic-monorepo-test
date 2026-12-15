from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator, field_validator


class ClinicServiceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=3000)
    category: str = Field(default="general", min_length=2, max_length=80)
    duration_minutes: int = Field(default=30, ge=5, le=1440)
    price: Decimal = Field(default=Decimal("0"), ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=8)

    @field_validator("name", "category")
    @classmethod
    def strip_required(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank")
        return value

    @field_validator("price")
    @classmethod
    def validate_price_precision(cls, value: Decimal) -> Decimal:
        parts = value.as_tuple()
        if len(parts.digits) > 12 or parts.exponent < -2:
            raise ValueError("Price supports up to 10 integer digits and 2 decimal places")
        return value

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        value = value.strip().upper()
        if not value.isalpha():
            raise ValueError("Currency must be an alphabetic code")
        return value


class ClinicServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=3000)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    duration_minutes: int | None = Field(default=None, ge=5, le=1440)
    price: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=8)
    is_active: bool | None = None


class ClinicServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tenant_id: int
    name: str
    description: str | None
    category: str
    duration_minutes: int
    price: Decimal
    currency: str
    is_active: bool
