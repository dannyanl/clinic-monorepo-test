from datetime import date, time
from pydantic import BaseModel, ConfigDict, Field, model_validator


class ScheduleBase(BaseModel):
    weekday: int = Field(ge=0, le=6, description="0=Lunes, 6=Domingo")
    start_time: time
    end_time: time
    slot_minutes: int = Field(default=30, ge=5, le=240)
    location_id: int | None = None

    @model_validator(mode="after")
    def validate_time_range(self):
        if self.end_time <= self.start_time:
            raise ValueError("Schedule end_time must be later than start_time")
        if (self.end_time.hour * 60 + self.end_time.minute - self.start_time.hour * 60 - self.start_time.minute) < self.slot_minutes:
            raise ValueError("Schedule window must fit at least one appointment slot")
        return self


class ScheduleCreate(ScheduleBase):
    pass


class ScheduleOut(ScheduleBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    doctor_id: int
    location_id: int | None = None


class AbsenceBase(BaseModel):
    start_date: date
    end_date: date
    reason: str | None = None


class AbsenceCreate(AbsenceBase):
    pass


class AbsenceOut(AbsenceBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    doctor_id: int
