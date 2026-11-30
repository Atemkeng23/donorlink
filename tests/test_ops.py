def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_ready_checks_the_database(client):
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_metrics_expose_http_and_stock(client, centre):
    client.get("/health")
    body = client.get("/metrics").text
    assert 'http_requests_total{method="GET",route="/health",status="200"}' in body
    assert 'donorlink_stock_units{blood_type="O-",centre="MI-NIGUARDA"} 0.0' in body


def test_unknown_urls_are_grouped(client):
    client.get("/does-not-exist/12345")
    body = client.get("/metrics").text
    assert 'route="unmatched"' in body
    assert "12345" not in body
