from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models import BloodType


class CentreIn(BaseModel):
    code: str = Field(min_length=2, max_length=20, pattern=r"^[A-Z0-9-]+$")
    name: str = Field(min_length=2, max_length=120)
    city: str = Field(min_length=2, max_length=80)


class CentreOut(CentreIn):
    pass


class DonorIn(BaseModel):
    blood_type: BloodType


class DonorOut(BaseModel):
    code: str
    blood_type: BloodType
    last_donation_on: date | None
    next_eligible_on: date


class AppointmentIn(BaseModel):
    donor_code: str
    centre_code: str
    scheduled_for: datetime


class AppointmentOut(AppointmentIn):
    id: int


class DonationIn(BaseModel):
    donor_code: str
    centre_code: str


class IssueIn(BaseModel):
    centre_code: str
    blood_type: BloodType
    units: int = Field(gt=0, le=50)


class StockOut(BaseModel):
    centre_code: str
    blood_type: BloodType
    units: int
    status: Literal["ok", "low", "critical"]
