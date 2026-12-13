from datetime import date, datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field

class InvoiceItemCreate(BaseModel):
    description: str = Field(min_length=2, max_length=255)
    quantity: Decimal = Field(gt=0, le=100000, max_digits=10, decimal_places=2)
    unit_price: Decimal = Field(ge=0, le=100000000, max_digits=12, decimal_places=2)
    tax_rate: Decimal = Field(default=0, ge=0, le=100, max_digits=5, decimal_places=2)

class InvoiceCreate(BaseModel):
    patient_id: int = Field(gt=0)
    appointment_id: int | None = Field(default=None, gt=0)
    currency: str = Field(default="USD", min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    issue_date: date | None = None
    due_date: date | None = None
    discount_total: Decimal = Field(default=0, ge=0, max_digits=12, decimal_places=2)
    notes: str | None = Field(default=None, max_length=2000)
    items: list[InvoiceItemCreate] = Field(min_length=1, max_length=100)

class InvoicePaymentCreate(BaseModel):
    amount: Decimal = Field(gt=0, le=100000000, max_digits=12, decimal_places=2)
    method: str = Field(default="cash", pattern=r"^(cash|card|bank_transfer|insurance|online|other)$")
    reference: str | None = Field(default=None, max_length=120)

class InsuranceClaimCreate(BaseModel):
    patient_insurance_id: int = Field(gt=0)
    claim_number: str = Field(min_length=3, max_length=64)
    amount_claimed: Decimal = Field(gt=0, le=100000000, max_digits=12, decimal_places=2)

class InsuranceClaimUpdate(BaseModel):
    status: str = Field(pattern=r"^(submitted|accepted|partially_approved|rejected|paid|cancelled)$")
    amount_approved: Decimal = Field(default=0, ge=0, le=100000000, max_digits=12, decimal_places=2)
    payer_reference: str | None = Field(default=None, max_length=120)
    response_notes: str | None = Field(default=None, max_length=2000)

class InvoiceItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    description: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    line_subtotal: Decimal
    line_tax: Decimal
    line_total: Decimal

class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tenant_id: int
    patient_id: int
    appointment_id: int | None
    invoice_number: str
    currency: str
    status: str
    subtotal: Decimal
    tax_total: Decimal
    discount_total: Decimal
    total: Decimal
    amount_paid: Decimal
    issue_date: date
    due_date: date | None
    notes: str | None
    created_at: datetime
    items: list[InvoiceItemOut]

class InsuranceClaimOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    invoice_id: int
    patient_insurance_id: int
    claim_number: str
    status: str
    amount_claimed: Decimal
    amount_approved: Decimal
    payer_reference: str | None
    response_notes: str | None
    submitted_at: datetime | None
    resolved_at: datetime | None
