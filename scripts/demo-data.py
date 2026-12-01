"""Load realistic demo data into a running DonorLink API.

Usage: python scripts/demo-data.py http://127.0.0.1:18000

Creates three centres, donors whose blood types follow the usual European distribution,
records donations, sends units to hospitals, and tries a few bookings that must be refused.
Only the standard library is used, so it runs anywhere Python 3.10+ is installed.
"""

import json
import random
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8000"
random.seed(42)

CENTRES = [
    ("MI-NIGUARDA", "Niguarda Blood Centre", "Milan"),
    ("TO-MOLINETTE", "Molinette Transfusion Service", "Turin"),
    ("RM-GEMELLI", "Gemelli Blood Bank", "Rome"),
]
# Approximate share of each blood type in Europe.
DISTRIBUTION = {"O+": 36, "A+": 35, "B+": 8, "O-": 6, "A-": 6, "AB+": 4, "B-": 2, "AB-": 1}


def call(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        BASE + path, data=data, method=method, headers={"content-type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"{}")


def main() -> None:
    for code, name, city in CENTRES:
        status, _ = call("POST", "/centres", {"code": code, "name": name, "city": city})
        print(f"centre {code}: {status}")

    types = list(DISTRIBUTION)
    weights = list(DISTRIBUTION.values())
    donors = []
    for _ in range(120):
        status, body = call("POST", "/donors", {"blood_type": random.choices(types, weights)[0]})
        if status == 201:
            donors.append(body)

    donations = 0
    for donor in donors:
        centre = random.choices([c[0] for c in CENTRES], [5, 3, 2])[0]
        status, _ = call("POST", "/donations", {"donor_code": donor["code"], "centre_code": centre})
        donations += status == 201
    print(f"donors: {len(donors)}, donations: {donations}")

    issued = 0
    for centre, blood_type, units in [
        ("MI-NIGUARDA", "O+", 8),
        ("MI-NIGUARDA", "A+", 6),
        ("MI-NIGUARDA", "O-", 3),
        ("TO-MOLINETTE", "O+", 5),
        ("RM-GEMELLI", "A+", 2),
    ]:
        status, _ = call(
            "POST",
            "/stock/issue",
            {"centre_code": centre, "blood_type": blood_type, "units": units},
        )
        issued += units if status == 200 else 0
    print(f"units issued to hospitals: {issued}")

    # Bookings that the business rules must refuse: donors who just gave blood.
    refused = 0
    soon = (datetime.now(UTC) + timedelta(days=7)).isoformat()
    for donor in donors[:10]:
        status, _ = call(
            "POST",
            "/appointments",
            {"donor_code": donor["code"], "centre_code": "MI-NIGUARDA", "scheduled_for": soon},
        )
        refused += status == 409
    print(f"bookings refused (56-day rule): {refused}/10")

    _, stock = call("GET", "/stock?centre=MI-NIGUARDA")
    print("MI-NIGUARDA stock:", {row["blood_type"]: row["units"] for row in stock})


if __name__ == "__main__":
    main()
