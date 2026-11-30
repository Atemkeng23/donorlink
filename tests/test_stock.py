def test_new_centre_has_every_blood_type_at_zero(client, centre):
    stock = client.get("/stock", params={"centre": centre}).json()
    assert len(stock) == 8
    assert all(row["units"] == 0 and row["status"] == "critical" for row in stock)


def test_duplicate_centre_is_rejected(client, centre):
    response = client.post("/centres", json={"code": centre, "name": "Again", "city": "Milan"})
    assert response.status_code == 409


def test_donation_adds_one_unit_and_blocks_the_next_one(client, centre, donor):
    payload = {"donor_code": donor["code"], "centre_code": centre}
    first = client.post("/donations", json=payload)
    assert first.status_code == 201
    assert first.json()["units"] == 1
    assert client.post("/donations", json=payload).status_code == 409
    assert client.get(f"/donors/{donor['code']}").json()["last_donation_on"] is not None


def test_issue_units(client, centre):
    for _ in range(5):
        donor = client.post("/donors", json={"blood_type": "A+"}).json()
        client.post("/donations", json={"donor_code": donor["code"], "centre_code": centre})
    response = client.post(
        "/stock/issue", json={"centre_code": centre, "blood_type": "A+", "units": 2}
    )
    assert response.status_code == 200
    assert response.json() == {
        "centre_code": centre,
        "blood_type": "A+",
        "units": 3,
        "status": "critical",
    }


def test_cannot_issue_more_than_the_stock(client, centre):
    response = client.post(
        "/stock/issue", json={"centre_code": centre, "blood_type": "B-", "units": 1}
    )
    assert response.status_code == 409
    assert "Only 0 unit(s)" in response.json()["detail"]


def test_stock_status_thresholds(client, centre):
    for _ in range(11):
        donor = client.post("/donors", json={"blood_type": "O+"}).json()
        client.post("/donations", json={"donor_code": donor["code"], "centre_code": centre})
    row = next(
        r for r in client.get("/stock", params={"centre": centre}).json() if r["blood_type"] == "O+"
    )
    assert row == {"centre_code": centre, "blood_type": "O+", "units": 11, "status": "ok"}
