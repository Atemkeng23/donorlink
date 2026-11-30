from datetime import UTC, date, datetime, timedelta


def test_donor_is_pseudonymous(client):
    body = client.post("/donors", json={"blood_type": "AB+"}).json()
    assert body["code"].startswith("D-")
    assert set(body) == {"code", "blood_type", "last_donation_on", "next_eligible_on"}


def test_unknown_blood_type_is_rejected(client):
    assert client.post("/donors", json={"blood_type": "C+"}).status_code == 422


def test_new_donor_is_eligible_today(client, donor):
    assert donor["next_eligible_on"] == date.today().isoformat()


def test_book_appointment(client, centre, donor):
    when = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    response = client.post(
        "/appointments",
        json={"donor_code": donor["code"], "centre_code": centre, "scheduled_for": when},
    )
    assert response.status_code == 201


def test_appointment_in_the_past_is_rejected(client, centre, donor):
    when = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    response = client.post(
        "/appointments",
        json={"donor_code": donor["code"], "centre_code": centre, "scheduled_for": when},
    )
    assert response.status_code == 422


def test_appointment_before_the_interval_is_rejected(client, centre, donor):
    client.post("/donations", json={"donor_code": donor["code"], "centre_code": centre})
    when = (datetime.now(UTC) + timedelta(days=30)).isoformat()
    response = client.post(
        "/appointments",
        json={"donor_code": donor["code"], "centre_code": centre, "scheduled_for": when},
    )
    assert response.status_code == 409
    expected = (date.today() + timedelta(days=56)).isoformat()
    assert expected in response.json()["detail"]


def test_unknown_donor_or_centre(client, centre):
    when = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    response = client.post(
        "/appointments",
        json={"donor_code": "D-NOPE", "centre_code": centre, "scheduled_for": when},
    )
    assert response.status_code == 404
