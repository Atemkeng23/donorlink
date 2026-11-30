import secrets
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import metrics
from app.config import Settings
from app.models import Appointment, BloodType, Centre, Donor, Stock
from app.schemas import (
    AppointmentIn,
    AppointmentOut,
    CentreIn,
    CentreOut,
    DonationIn,
    DonorIn,
    DonorOut,
    IssueIn,
    StockOut,
)

router = APIRouter()


def get_session(request: Request):
    with request.app.state.session_factory() as session:
        yield session


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def _centre(session: Session, code: str) -> Centre:
    centre = session.scalar(select(Centre).where(Centre.code == code))
    if centre is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Centre {code} not found")
    return centre


def _donor(session: Session, code: str) -> Donor:
    donor = session.scalar(select(Donor).where(Donor.code == code))
    if donor is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Donor {code} not found")
    return donor


def _next_eligible(donor: Donor, settings: Settings) -> date:
    if donor.last_donation_on is None:
        return date.today()
    return donor.last_donation_on + timedelta(days=settings.min_days_between_donations)


def _stock_row(session: Session, centre: Centre, blood_type: BloodType) -> Stock:
    row = session.scalar(
        select(Stock).where(Stock.centre_id == centre.id, Stock.blood_type == blood_type)
    )
    if row is None:
        row = Stock(centre_id=centre.id, blood_type=blood_type, units=0)
        session.add(row)
    return row


def _stock_out(centre: Centre, row: Stock, settings: Settings) -> StockOut:
    if row.units <= settings.critical_stock_units:
        level = "critical"
    elif row.units <= settings.low_stock_units:
        level = "low"
    else:
        level = "ok"
    return StockOut(
        centre_code=centre.code, blood_type=row.blood_type, units=row.units, status=level
    )


def _donor_out(donor: Donor, settings: Settings) -> DonorOut:
    return DonorOut(
        code=donor.code,
        blood_type=donor.blood_type,
        last_donation_on=donor.last_donation_on,
        next_eligible_on=_next_eligible(donor, settings),
    )


@router.get("/health", tags=["ops"])
def health() -> dict:
    """Liveness: the process answers."""
    return {"status": "ok"}


@router.get("/ready", tags=["ops"])
def ready(session: Session = Depends(get_session)) -> dict:
    """Readiness: the database answers too."""
    try:
        session.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "database unavailable") from exc
    return {"status": "ready"}


@router.post("/centres", status_code=201, response_model=CentreOut, tags=["centres"])
def create_centre(body: CentreIn, session: Session = Depends(get_session)):
    if session.scalar(select(Centre).where(Centre.code == body.code)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Centre {body.code} already exists")
    centre = Centre(**body.model_dump())
    session.add(centre)
    session.flush()
    for blood_type in BloodType:
        session.add(Stock(centre_id=centre.id, blood_type=blood_type, units=0))
    session.commit()
    return body


@router.get("/centres", response_model=list[CentreOut], tags=["centres"])
def list_centres(session: Session = Depends(get_session)):
    centres = session.scalars(select(Centre).order_by(Centre.code))
    return [CentreOut(code=c.code, name=c.name, city=c.city) for c in centres]


@router.post("/donors", status_code=201, response_model=DonorOut, tags=["donors"])
def create_donor(
    body: DonorIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    donor = Donor(code="D-" + secrets.token_hex(4).upper(), blood_type=body.blood_type)
    session.add(donor)
    session.commit()
    return _donor_out(donor, settings)


@router.get("/donors/{code}", response_model=DonorOut, tags=["donors"])
def get_donor(
    code: str,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    return _donor_out(_donor(session, code), settings)


@router.post("/appointments", status_code=201, response_model=AppointmentOut, tags=["appointments"])
def book_appointment(
    body: AppointmentIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    donor = _donor(session, body.donor_code)
    centre = _centre(session, body.centre_code)
    when = body.scheduled_for
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    if when <= datetime.now(UTC):
        metrics.APPOINTMENTS_REJECTED.labels("past_date").inc()
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Appointment must be in the future"
        )
    eligible_on = _next_eligible(donor, settings)
    if when.date() < eligible_on:
        metrics.APPOINTMENTS_REJECTED.labels("not_eligible").inc()
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Donor is not eligible before {eligible_on.isoformat()}"
        )
    appointment = Appointment(donor_id=donor.id, centre_id=centre.id, scheduled_for=when)
    session.add(appointment)
    session.commit()
    metrics.APPOINTMENTS.inc()
    return AppointmentOut(id=appointment.id, **body.model_dump())


@router.post("/donations", status_code=201, response_model=StockOut, tags=["stock"])
def record_donation(
    body: DonationIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    donor = _donor(session, body.donor_code)
    centre = _centre(session, body.centre_code)
    if date.today() < _next_eligible(donor, settings):
        raise HTTPException(status.HTTP_409_CONFLICT, "Donor gave blood too recently")
    donor.last_donation_on = date.today()
    row = _stock_row(session, centre, donor.blood_type)
    row.units += 1
    session.commit()
    metrics.DONATIONS.labels(donor.blood_type.value).inc()
    return _stock_out(centre, row, settings)


@router.post("/stock/issue", response_model=StockOut, tags=["stock"])
def issue_units(
    body: IssueIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    centre = _centre(session, body.centre_code)
    row = _stock_row(session, centre, body.blood_type)
    if row.units < body.units:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Only {row.units} unit(s) of {body.blood_type.value} available",
        )
    row.units -= body.units
    session.commit()
    metrics.UNITS_ISSUED.labels(body.blood_type.value).inc(body.units)
    return _stock_out(centre, row, settings)


@router.get("/stock", response_model=list[StockOut], tags=["stock"])
def list_stock(
    centre: str | None = None,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    query = select(Centre, Stock).join(Stock, Stock.centre_id == Centre.id)
    if centre:
        query = query.where(Centre.code == centre)
    rows = session.execute(query.order_by(Centre.code, Stock.blood_type))
    return [_stock_out(c, s, settings) for c, s in rows]
