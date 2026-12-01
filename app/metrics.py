import logging
import time
from collections.abc import Callable

from fastapi import FastAPI, Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    Counter,
    Histogram,
    generate_latest,
)
from prometheus_client.core import GaugeMetricFamily
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BloodType, Centre, Stock

log = logging.getLogger("donorlink.metrics")

REQUEST_COUNT = Counter(
    "http_requests_total", "Total number of HTTP requests", ["method", "route", "status"]
)
LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5),
)
DONATIONS = Counter("donorlink_donations_total", "Blood donations recorded", ["blood_type"])
UNITS_ISSUED = Counter("donorlink_units_issued_total", "Blood units issued", ["blood_type"])
APPOINTMENTS = Counter("donorlink_appointments_booked_total", "Appointments booked")
APPOINTMENTS_REJECTED = Counter(
    "donorlink_appointments_rejected_total", "Bookings refused", ["reason"]
)

# Create every labelled series at 0 when the process starts. Otherwise a series appears with
# its first value already counted, and increase() or rate() never see that first event.
for _blood_type in BloodType:
    DONATIONS.labels(_blood_type.value)
    UNITS_ISSUED.labels(_blood_type.value)
for _reason in ("past_date", "not_eligible"):
    APPOINTMENTS_REJECTED.labels(_reason)


class StockCollector:
    """Reads the stock from the database at scrape time.

    Every replica reports the same values, so queries use max by (centre, blood_type).
    """

    def __init__(self) -> None:
        self.session_factory: Callable[[], Session] | None = None

    def collect(self):
        gauge = GaugeMetricFamily(
            "donorlink_stock_units", "Blood units in stock", labels=["centre", "blood_type"]
        )
        if self.session_factory is not None:
            try:
                with self.session_factory() as session:
                    rows = session.execute(
                        select(Centre.code, Stock.blood_type, Stock.units).join(
                            Centre, Centre.id == Stock.centre_id
                        )
                    )
                    for centre, blood_type, units in rows:
                        gauge.add_metric([centre, blood_type.value], units)
            except Exception:  # a scrape must never fail because of the database
                log.warning("stock metrics unavailable: database query failed", exc_info=True)
        yield gauge


STOCK = StockCollector()
REGISTRY.register(STOCK)


def setup_metrics(app: FastAPI) -> None:
    @app.middleware("http")
    async def record_metrics(request: Request, call_next):
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            path = route.path if route else "unmatched"
            if path != "/metrics":
                LATENCY.labels(request.method, path).observe(time.perf_counter() - start)
                REQUEST_COUNT.labels(request.method, path, str(status)).inc()

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
