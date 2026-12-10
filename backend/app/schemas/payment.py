from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


class PaymentCreate(BaseModel):
    appointment_id: int = Field(gt=0)
    # Deprecated client fields retained for compatibility; the API ignores them.
    amount: Decimal | None = None
    currency: str | None = None
    provider: str = "manual"
    success_url: str | None = Field(default=None, max_length=2048)
    cancel_url: str | None = Field(default=None, max_length=2048)


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    appointment_id: int
    amount: Decimal
    currency: str
    provider: str
    status: str
    checkout_url: str | None = None
    provider_ref: str | None = None
    created_at: datetime
