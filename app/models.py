import enum
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class BloodType(enum.StrEnum):
    O_NEG = "O-"
    O_POS = "O+"
    A_NEG = "A-"
    A_POS = "A+"
    B_NEG = "B-"
    B_POS = "B+"
    AB_NEG = "AB-"
    AB_POS = "AB+"


BLOOD_TYPE = Enum(BloodType, values_callable=lambda e: [m.value for m in e], name="blood_type")


class Centre(Base):
    __tablename__ = "centres"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80))


class Donor(Base):
    """A donor is pseudonymous: no name, no contact details, only a random code."""

    __tablename__ = "donors"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(12), unique=True)
    blood_type: Mapped[BloodType] = mapped_column(BLOOD_TYPE)
    last_donation_on: Mapped[date | None] = mapped_column(Date, default=None)


class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[int] = mapped_column(primary_key=True)
    donor_id: Mapped[int] = mapped_column(ForeignKey("donors.id"))
    centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"))
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Stock(Base):
    __tablename__ = "stock"
    __table_args__ = (UniqueConstraint("centre_id", "blood_type"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"))
    blood_type: Mapped[BloodType] = mapped_column(BLOOD_TYPE)
    units: Mapped[int] = mapped_column(Integer, default=0)
